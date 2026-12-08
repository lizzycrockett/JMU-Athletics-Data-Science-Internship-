#!/usr/bin/env python3
"""
FMS auto-scorer for OptiTrack Motive CSV exports.

    python fms_scorer.py  <folder of csv files>  [--known known_scores.json] [--out results]

What it does, in order (every decision is explained next to the code and printed in the
"decision trail" it writes to results/decision_trail.md):

  1. LOAD      read each CSV (7 header rows, 120 fps, positions in mm, Y = up)
  2. IDENTIFY  work out WHO (which skeleton) and WHICH MOVEMENT (squat / leg raise / push-up),
               from the filename first, with a data-based check as a safety net
  3. MEASURE   turn bone positions into the numbers the FMS sheet talks about
  4. SCORE     apply the FMS rubric (3 / 2 / 1) to those numbers
  5. REPORT    one row per person per movement, with a confidence flag and the reasons

HONEST STATUS: the thresholds are taken from the FMS rubric wording plus standard anatomy, then
nudged using ONE person's trainer scores (Elizabeth: squat 2, leg raises 2/2, push-up 1). Four
labels cannot prove the thresholds are right. Anything that lands close to a cutoff is flagged
"borderline". Pain (score 0) cannot be seen in motion capture and is never assigned.
"""
import argparse, csv, glob, json, os, re, sys
import numpy as np
import pandas as pd
from scipy.signal import find_peaks

# =====================================================================================
# THRESHOLDS  (all in one place so you can change a decision without hunting through code)
# =====================================================================================
T = dict(
    # --- cleaning ---
    SKIP_S=1.0,                 # drop the first second: every file starts with a calibration spike / person getting into place
    LYING_HEAD_Y_MM=260,        # head lower than this = lying on the floor (lying head sits at ~90-200 mm in these files)
    # --- deep squat (FMS sheet: torso parallel with tibia or more vertical; femur below horizontal;
    #                 knees aligned over feet; dowel aligned over feet; heels elevated = a 2) ---
    SQ_FEMUR_ABOVE_HORIZ_MAX_DEG=3.0,   # hip may be at most 3 deg above knee height; allows for joint-centre error vs the trainer's eye
    SQ_TORSO_MINUS_SHIN_MAX_DEG=0.0,    # torso lean must not exceed shin lean ("parallel or more vertical"). NO tolerance on purpose, see guide
    SQ_KNEE_WIDTH_RATIO_MIN=0.85,       # knee gap must stay >= 85% of ankle gap (knees not collapsing inward). Unvalidated, seen 0.92-1.07
    # --- active straight-leg raise (rubric: ankle line between mid-thigh and ASIS = 3, mid-thigh and knee = 2,
    #                                 below the knee joint line = 1; resting leg must stay neutral) ---
    LR_ASIS_ABOVE_HIP_MM=50,            # ASIS sits ~5 cm toward the head from the hip joint centre (standard hip-centre estimates). Approximate
    LR_REST_LIMB_MAX_LIFT_MM=50,        # resting knee/ankle may rise at most 5 cm. Unvalidated, seen 0-21 mm
    # --- trunk-stability push-up (rubric: body lifts as ONE unit, no lag in the spine) ---
    PU_MIN_CHEST_RISE_MM=250,           # a real repetition lifts the chest >= 25 cm
    PU_MAX_HIPS_LAG_S=0.15,             # hips may reach half-height at most 0.15 s after the chest
    PU_MAX_HIP_OFFSET_MM=75,            # hips may sit at most 7.5 cm off the straight shoulder-to-ankle line (pike or sag)
    # --- "this is too close to call" margins (about the size of the measurement noise) ---
    BORDER_DEG=3.0, BORDER_S=0.05, BORDER_MM=25.0, BORDER_LAG_S=0.05, BORDER_RATIO=0.05,
)

# =====================================================================================
# 1. LOAD + small helpers
# =====================================================================================
def load_mocap(path):
    """OptiTrack Motive export: 7 header rows, then 1 row per frame. Keep only bone POSITION columns,
    named 'Subject:Bone|X/Y/Z'. Drop the first SKIP_S seconds."""
    with open(path, newline="") as fh:
        r = csv.reader(fh)
        hdr = [next(r) for _ in range(7)]
    types, names, comp, axis = hdr[2], hdr[3], hdr[5], hdr[6]
    raw = pd.read_csv(path, skiprows=7, header=None, low_memory=False)
    keep = [c for c in range(2, raw.shape[1]) if types[c] == "Bone" and comp[c] == "Position"]
    df = raw[[0, 1] + keep].copy()
    df.columns = ["Frame", "Time"] + [f"{names[c]}|{axis[c]}" for c in keep]
    df = df.apply(pd.to_numeric, errors="coerce")
    df = df[df["Time"] >= df["Time"].iloc[0] + T["SKIP_S"]].reset_index(drop=True)
    return df

def subjects(df):
    return sorted({c.split(":")[0] for c in df.columns[2:] if ":" in c})

def P(df, subj, bone):
    """(n,3) positions of one bone; short gaps filled by straight-line interpolation."""
    a = df[[f"{subj}:{bone}|{x}" for x in "XYZ"]].to_numpy(float)
    return pd.DataFrame(a).interpolate(limit_direction="both").to_numpy().copy()

def smooth(x, n=12):                       # 12 frames = 0.1 s moving average
    return pd.Series(x).rolling(n, center=True, min_periods=1).mean().to_numpy().copy()

def angle3(a, b, c):                       # angle at b between a-b and c-b, degrees
    v1, v2 = a - b, c - b
    cs = (v1 * v2).sum(-1) / (np.linalg.norm(v1, axis=-1) * np.linalg.norm(v2, axis=-1) + 1e-9)
    return np.degrees(np.arccos(np.clip(cs, -1, 1)))

def from_vertical(v):                      # angle between a vector and straight up, 0-90 deg
    return np.degrees(np.arccos(np.clip(np.abs(v[:, 1]) / (np.linalg.norm(v, axis=1) + 1e-9), 0, 1)))

# =====================================================================================
# 2. IDENTIFY: who is it, and which movement is it
# =====================================================================================
def clean_name(path):
    return re.sub(r"^[0-9a-f]{8}-", "", os.path.basename(path)).lower()   # strip an upload hash prefix

def pick_subject(df, filename):
    """DECISION: if a skeleton's name appears in the filename, use it. This matters because some files contain a
    second skeleton (e.g. Marianne walking around, or frozen, in Elizabeth's leg-raise files). If no name matches,
    fall back to the skeleton that moves the most."""
    subs = subjects(df)
    for s in subs:
        if s.lower() in filename:
            return s
    if len(subs) == 1:
        return subs[0]
    return max(subs, key=lambda s: np.ptp(P(df, s, "Head"), axis=0).sum())

def movement_from_filename(fn):
    if "squat" in fn: return "squat"
    if "leg-raise" in fn or "leg_raise" in fn or "legraise" in fn: return "leg_raise"
    if "push" in fn: return "push_up"
    return None

def movement_from_data(df, subj):
    """DECISION (safety net): separate the movements from the body's own behaviour.
       standing the whole time + hips drop a lot        -> squat
       lying + a foot rises above ~60 cm                 -> leg raise
       lying/planking + chest rises, feet stay low       -> push-up"""
    head = smooth(P(df, subj, "Head")[:, 1])
    lying_frac = np.mean(head < T["LYING_HEAD_Y_MM"])
    if lying_frac < 0.2:
        hip = smooth(P(df, subj, subj)[:, 1])
        return "squat" if np.ptp(hip) > 150 else None
    ankle_max = max(smooth(P(df, subj, s + "Foot")[:, 1]).max() for s in "LR")
    if ankle_max > 600: return "leg_raise"
    if smooth(P(df, subj, "Chest")[:, 1]).max() > 250: return "push_up"
    return None

def side_from_data(df, subj):
    return "left" if smooth(P(df, subj, "LFoot")[:, 1]).max() > smooth(P(df, subj, "RFoot")[:, 1]).max() else "right"

# =====================================================================================
# 3. MEASURE  (one function per movement)
# =====================================================================================
def measure_squat(df, s):
    """Look at the single moment the hips are lowest (the bottom of the squat)."""
    root = smooth(P(df, s, s)[:, 1]); i = int(np.argmin(root))
    fem, shin = [], []
    for side in "LR":
        H, K, A = P(df, s, side + "Thigh"), P(df, s, side + "Shin"), P(df, s, side + "Foot")   # hip, knee, ankle joint centres
        horiz = np.linalg.norm((H - K)[i, [0, 2]])
        fem.append(np.degrees(np.arctan2(H[i, 1] - K[i, 1], horiz)))   # + = hip still above knee; <= 0 = hip at/below knee
        shin.append(from_vertical(K - A)[i])
    torso = from_vertical(P(df, s, "Chest") - P(df, s, s))[i]
    kw = np.linalg.norm((P(df, s, "LShin") - P(df, s, "RShin"))[i, [0, 2]])
    aw = np.linalg.norm((P(df, s, "LFoot") - P(df, s, "RFoot"))[i, [0, 2]])
    return dict(femur_above_horizontal_deg=float(np.mean(fem)), torso_lean_deg=float(torso), shin_lean_deg=float(np.mean(shin)),
                torso_minus_shin_deg=float(torso - np.mean(shin)), knee_to_ankle_width=float(kw / aw),
                hip_drop_mm=float(np.median(root[:60]) - root[i]))

def measure_leg_raise(df, s, side):
    """Find each raise (the ankle peaks while lying down) and ask WHERE the ankle ends up along the resting thigh:
         0 = hip joint, 0.5 = mid-thigh, 1 = knee joint line.   Also check the resting leg stays still."""
    mv, rs = ("L", "R") if side == "left" else ("R", "L")
    ank = P(df, s, mv + "Foot"); rh, rk, ra = P(df, s, rs + "Thigh"), P(df, s, rs + "Shin"), P(df, s, rs + "Foot")
    lying = smooth(P(df, s, "Head")[:, 1]) < T["LYING_HEAD_Y_MM"]
    y = np.where(lying, smooth(ank[:, 1]), -1)
    pk, _ = find_peaks(y, prominence=150, distance=60)
    axis = (rk - rh)[lying].mean(0); axis[1] = 0; axis /= np.linalg.norm(axis)     # body axis = along the resting thigh, flat
    L = float(np.linalg.norm((rk - rh)[lying].mean(0)))                              # resting thigh length (mm)
    rk0, ra0 = np.median(rk[lying, 1]), np.median(ra[lying, 1])
    raises = []
    for p in pk:
        raises.append(dict(s=float(np.dot(ank[p] - rh[p], axis) / L), ankle_height_mm=float(ank[p, 1]),
                           rest_knee_lift_mm=float(rk[p, 1] - rk0), rest_ankle_lift_mm=float(ra[p, 1] - ra0),
                           knee_angle_deg=float(angle3(P(df, s, mv + "Thigh")[p], P(df, s, mv + "Shin")[p], ank[p]))))
    return dict(thigh_len_mm=L, raises=raises)

def measure_push_up(df, s):
    """Find each lift (chest peaks). For each: how far the chest rose, whether the hips follow the chest as one
       unit (timing lag + sideways distance of the hips from the shoulder-to-ankle line)."""
    t = df["Time"].to_numpy()
    ch, hp = P(df, s, "Chest"), P(df, s, s)
    sh = (P(df, s, "LShoulder") + P(df, s, "RShoulder")) / 2; an = (P(df, s, "LFoot") + P(df, s, "RFoot")) / 2
    y, h = smooth(ch[:, 1]), smooth(hp[:, 1])
    pk, _ = find_peaks(y, prominence=100, distance=240)
    lifts = []
    for p in pk:
        a = max(0, p - 240); o = a + int(np.argmin(y[a:p]))          # lift starts at the lowest point in the 2 s before the top
        def t_half(v): return t[o + np.where(v[o:p + 1] >= v[o] + 0.5 * (v[p] - v[o]))[0][0]]
        line = (sh[p] - an[p]) / np.linalg.norm(sh[p] - an[p])
        perp = (hp[p] - an[p]) - np.dot(hp[p] - an[p], line) * line
        lifts.append(dict(t_top_s=float(t[p] - t[0]), chest_top_mm=float(y[p]), chest_rise_mm=float(y[p] - y[o]),
                          hips_lag_s=float(t_half(h) - t_half(y)),
                          hip_offset_mm=float(np.sign(perp[1]) * np.linalg.norm(perp)),     # + = hips piked above the line, - = sagging below
                          body_line_deg=float(angle3(sh[p], hp[p], an[p]))))
    return dict(lifts=lifts)

# =====================================================================================
# 4. SCORE  (each check returns (passed, margin_is_borderline, text))
# =====================================================================================
def chk(label, value, cutoff, kind, unit, border, fmt="{:.1f}"):
    """kind '<=': pass if value <= cutoff.  kind '>=': pass if value >= cutoff."""
    ok = value <= cutoff if kind == "<=" else value >= cutoff
    near = abs(value - cutoff) < border
    txt = f"{label}: {fmt.format(value)}{unit} (need {kind} {fmt.format(cutoff)}{unit}) -> {'PASS' if ok else 'FAIL'}{'  [borderline]' if near else ''}"
    return ok, near, txt

def score_squat_attempt(m):
    c = [chk("femur above horizontal", m["femur_above_horizontal_deg"], T["SQ_FEMUR_ABOVE_HORIZ_MAX_DEG"], "<=", "°", T["BORDER_DEG"]),
         chk("torso lean minus shin lean", m["torso_minus_shin_deg"], T["SQ_TORSO_MINUS_SHIN_MAX_DEG"], "<=", "°", T["BORDER_DEG"]),
         chk("knee/ankle width ratio", m["knee_to_ankle_width"], T["SQ_KNEE_WIDTH_RATIO_MIN"], ">=", "", T["BORDER_RATIO"], "{:.2f}")]
    return all(x[0] for x in c), any(x[1] for x in c), [x[2] for x in c]

def score_squat(attempts):
    """FMS logic: clean standard attempt = 3. Otherwise, clean attempt with heels raised = 2. Otherwise 1."""
    trail, border = [], False
    std, mod = attempts.get("standard"), attempts.get("heels_raised")
    if std is None:
        return None, False, ["No standard (heels flat) squat file, so a 3 cannot be ruled in or out."]
    ok, near, t = score_squat_attempt(std); trail += ["STANDARD attempt:"] + ["   " + x for x in t]; border |= near
    if ok: return 3, border, trail
    if mod is None:
        return None, border, trail + ["Standard attempt failed but there is no heels-raised file: score is 2 or 1 (cannot tell)."]
    ok, near, t = score_squat_attempt(mod); trail += ["HEELS-RAISED attempt:"] + ["   " + x for x in t]; border |= near
    return (2 if ok else 1), border, trail

def score_leg_raise(m):
    L = m["thigh_len_mm"]
    s_asis = -T["LR_ASIS_ABOVE_HIP_MM"] / L
    mid = (s_asis + 1.0) / 2.0              # mid-thigh = halfway between ASIS and the knee joint line
    trail = [f"Cutoffs along the resting thigh (0=hip joint, 1=knee): 3 if <= {mid:.2f} (mid-thigh), 2 if <= 1.00 (knee line), else 1"]
    best = None
    for k, r in enumerate(m["raises"], 1):
        neutral = max(abs(r["rest_knee_lift_mm"]), abs(r["rest_ankle_lift_mm"])) <= T["LR_REST_LIMB_MAX_LIFT_MM"]
        trail.append(f"raise {k}: ankle at {r['s']:.2f} along thigh, resting leg moved {max(abs(r['rest_knee_lift_mm']), abs(r['rest_ankle_lift_mm'])):.0f} mm -> "
                     f"{'neutral' if neutral else 'NOT neutral'}")
        if neutral and (best is None or r["s"] < best["s"]): best = r
    if best is None:
        return 1, False, trail + ["No raise with a neutral resting leg."]
    sc = 3 if best["s"] <= mid else 2 if best["s"] <= 1.0 else 1
    near = min(abs(best["s"] - mid), abs(best["s"] - 1.0)) < T["BORDER_S"]
    trail.append(f"best raise = {best['s']:.2f} -> score {sc}{'  [borderline]' if near else ''}")
    return sc, near, trail

def push_up_lift_ok(l):
    c = [chk("chest rise", l["chest_rise_mm"], T["PU_MIN_CHEST_RISE_MM"], ">=", " mm", T["BORDER_MM"], "{:.0f}"),
         chk("hips lag behind chest", l["hips_lag_s"], T["PU_MAX_HIPS_LAG_S"], "<=", " s", T["BORDER_LAG_S"], "{:.2f}"),
         chk("hip distance from straight line", abs(l["hip_offset_mm"]), T["PU_MAX_HIP_OFFSET_MM"], "<=", " mm", T["BORDER_MM"], "{:.0f}")]
    return all(x[0] for x in c), any(x[1] for x in c), [x[2] for x in c]

def score_push_up(attempts):
    """FMS logic: clean lift in the standard hand position = 3; clean lift in the easier hand position = 2; neither = 1.
       A lift is clean if the chest really rises and the body moves as one unit."""
    trail, border = [], False
    for name, val in (("standard hands", 3), ("easier hands", 2)):
        key = "standard" if val == 3 else "modified"
        m = attempts.get(key)
        if m is None:
            trail.append(f"{name}: no file."); continue
        any_ok = False
        for k, l in enumerate(m["lifts"], 1):
            ok, near, t = push_up_lift_ok(l); border |= near; any_ok |= ok
            trail += [f"{name}, lift {k} at {l['t_top_s']:.1f}s -> {'CLEAN' if ok else 'not clean'}"] + ["   " + x for x in t]
        if not m["lifts"]: trail.append(f"{name}: no lift found.")
        if any_ok: return val, border, trail
    if "standard" not in attempts and "modified" not in attempts: return None, False, trail
    return 1, border, trail

# =====================================================================================
# 5. RUN everything + REPORT
# =====================================================================================
def collect(folder):
    """Read every motion-capture csv in a folder and measure it. Returns ({(person, movement): {attempt: measures}}, log lines).
    Measuring is the slow part; scoring from these measures is instant (the calibrator relies on that)."""
    files = sorted(glob.glob(os.path.join(folder, "*.csv")))
    store, log = {}, []
    for f in files:
        fn = clean_name(f)
        # DECISION: never crash on a stray file. Only OptiTrack Motive exports start with "Format Version";
        # anything else (e.g. a results csv uploaded by mistake) is skipped with a message.
        with open(f, newline="") as fh:
            first = fh.readline()
        if not first.startswith("Format Version"):
            log.append(f"{fn}: SKIPPED (not an OptiTrack motion-capture export)"); continue
        df = load_mocap(f)
        if not subjects(df):
            log.append(f"{fn}: SKIPPED (no skeleton bone positions found)"); continue
        s = pick_subject(df, fn)
        mv_name, mv_data = movement_from_filename(fn), movement_from_data(df, s)
        mv = mv_name or mv_data
        note = "" if (mv_name is None or mv_name == mv_data) else f"  !! filename says {mv_name} but the data looks like {mv_data}"
        log.append(f"{fn}: person={s}, movement={mv} (data check: {mv_data}){note}")
        if mv is None: continue
        mod = "mod" in fn
        if mv == "squat":     key, val = (s, "squat"), ("heels_raised" if mod else "standard", measure_squat(df, s))
        elif mv == "push_up": key, val = (s, "push_up"), ("modified" if mod else "standard", measure_push_up(df, s))
        else:
            side = ("left" if "left" in fn else "right" if "right" in fn else side_from_data(df, s))
            key, val = (s, f"leg_raise_{side}"), ("only", measure_leg_raise(df, s, side))
        store.setdefault(key, {})[val[0]] = val[1]
    return store, log

def score_group(mv, att):
    """Score one person's one movement from its measures, using the current thresholds in T."""
    if mv == "squat": return score_squat(att)
    if mv == "push_up": return score_push_up(att)
    return score_leg_raise(att["only"])

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder"); ap.add_argument("--out", default="results"); ap.add_argument("--known", default=None)
    ap.add_argument("--thresholds", default=None, help="json made by fms_calibrate.py; overrides the default thresholds")
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    if a.thresholds:
        T.update(json.load(open(a.thresholds))["thresholds"]); print("Using calibrated thresholds from", a.thresholds)
    store, log = collect(a.folder)
    if not store:
        print("\n".join(log)); sys.exit("No scorable FMS files found in that folder.")
    rows, trail_md = [], ["# Decision trail\n"]
    trail_md += ["## File identification\n"] + [f"- {x}" for x in log] + [""]
    for (who, mv), att in sorted(store.items()):
        sc, near, tr = score_group(mv, att)
        rows.append(dict(person=who, movement=mv, score=sc if sc is not None else "undetermined", confidence="borderline" if near else "clear"))
        trail_md += [f"## {who}: {mv}  ->  score {sc if sc is not None else 'undetermined'} ({'borderline' if near else 'clear'})\n"] + [f"    {x}" for x in tr] + [""]
    res = pd.DataFrame(rows)
    if a.known:
        known = json.load(open(a.known))
        res["trainer_score"] = [known.get(r.person, {}).get(r.movement, "") for r in res.itertuples()]
        res["match"] = [("" if r.trainer_score == "" else "yes" if r.trainer_score == r.score else "NO") for r in res.itertuples()]
    res.to_csv(os.path.join(a.out, "fms_scores.csv"), index=False)
    open(os.path.join(a.out, "decision_trail.md"), "w").write("\n".join(trail_md))
    print("\n".join(log)); print(); print(res.to_string(index=False))

if __name__ == "__main__":
    main()
