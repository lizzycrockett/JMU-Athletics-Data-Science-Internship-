"""
Recreate the good-vs-bad form DTW analysis from raw OptiTrack CSV exports.

Requires: numpy, pandas, scipy, matplotlib   (pip install numpy pandas scipy matplotlib)

Usage:
    python recreate_dtw_analysis.py --data-dir path/to/csvs --out-dir results

Expects these files in --data-dir:
    curls-5good-5bad.csv, five-push-ups.csv, jumping-jack-5good-5bad.csv

WALKTHROUGH (each numbered step matches a section below)
  1. LOAD     Read the OptiTrack CSV (7 header rows, then one row per frame, 120 fps).
              Column names look like "Elizabeth:RFArm|Bone|Position|X"; we keep one person's columns.
  2. ANGLES   Turn 3D positions into one 1-D angle per frame.
                elbow angle     = angle at the elbow between upper-arm and forearm  (curls, push-ups)
                arm-raise angle = angle of upper arm from straight down             (jumping jacks)
  3. SEGMENT  Find each rep's extreme point (most-flexed elbow / arms overhead) with peak detection,
              then cut the recording at the midpoints between neighbouring extremes.
  4. DTW      For every pair of reps, stretch/compress time to best align the two angle curves, sum the
              angle differences along that alignment, divide by the alignment length (deg per step).
  5. COMPARE  Average the pairwise numbers by group: good-vs-good, bad-vs-bad, good-vs-bad,
              and left-arm-vs-right-arm of the same rep.
"""
import argparse, csv, os
import numpy as np, pandas as pd
from scipy.signal import find_peaks
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

DS = 4  # downsample 120 fps -> 30 fps (angles are smooth; DTW is 16x faster)

# ---------------------------------------------------------------- 1. LOAD
def load_optitrack(path):
    with open(path, newline="") as fh:
        rows = [next(csv.reader(fh)) for _ in range(1)]  # touch file
    with open(path, newline="") as fh:
        reader = csv.reader(fh)
        hdr = [next(reader) for _ in range(7)]
    types, names, comp, axis = hdr[2], hdr[3], hdr[5], hdr[6]
    df = pd.read_csv(path, skiprows=7, header=None, low_memory=False)
    df.columns = ["Frame", "Time"] + [f"{names[c]}|{types[c]}|{comp[c]}|{axis[c]}" for c in range(2, df.shape[1])]
    return df.apply(pd.to_numeric, errors="coerce")

def subject(df, name):
    keep = [c for c in df.columns[2:] if c.startswith(name + ":")]
    out = df[["Frame", "Time"] + keep].copy()
    out.columns = ["Frame", "Time"] + [c[len(name) + 1:] for c in keep]
    return out

# ---------------------------------------------------------------- 2. ANGLES
def pos(df, bone):
    cols = [f"{bone}|Bone|Position|{a}" for a in "XYZ"]
    return pd.DataFrame(df[cols].to_numpy(float)).interpolate(limit_direction="both").to_numpy()

def elbow_angle(df, side):
    up, fa, ha = pos(df, f"{side}UArm"), pos(df, f"{side}FArm"), pos(df, f"{side}Hand")
    v1, v2 = up - fa, ha - fa
    c = (v1 * v2).sum(1) / (np.linalg.norm(v1, axis=1) * np.linalg.norm(v2, axis=1))
    return np.degrees(np.arccos(np.clip(c, -1, 1)))

def arm_raise_angle(df, side):
    v = pos(df, f"{side}FArm") - pos(df, f"{side}UArm")          # shoulder -> elbow
    c = v[:, 1] / np.linalg.norm(v, axis=1)                       # Y axis = up
    return 180 - np.degrees(np.arccos(np.clip(c, -1, 1)))        # 0 = arm down, 180 = overhead

# ---------------------------------------------------------------- 3. SEGMENT
def anchors(sig, t, region, kind, min_gap_s, prominence):
    dt = np.median(np.diff(t))
    ii = np.where((t >= region[0]) & (t <= region[1]))[0]
    s = sig[ii] if kind == "peak" else -sig[ii]
    pk, _ = find_peaks(s, distance=int(min_gap_s / dt), prominence=prominence)
    return t[ii][pk]

def windows(region, a):
    b = [region[0]] + [(a[i] + a[i + 1]) / 2 for i in range(len(a) - 1)] + [region[1]]
    return list(zip(b[:-1], b[1:]))

def cut(t, R, L, wins):
    out = []
    for a, b in wins:
        ii = np.where((t >= a) & (t <= b))[0]
        out.append({"start": a, "end": b, "R": R[ii][::DS], "L": L[ii][::DS]})
    return out

# ---------------------------------------------------------------- 4. DTW
def dtw(a, b):
    """1-D DTW with |difference| cost. Returns average cost per aligned step (degrees)."""
    n, m = len(a), len(b)
    D = np.full((n + 1, m + 1), np.inf); Ln = np.zeros((n + 1, m + 1)); D[0, 0] = 0
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            d1, d2, d3 = D[i - 1, j - 1], D[i - 1, j], D[i, j - 1]
            if d1 <= d2 and d1 <= d3: best, bl = d1, Ln[i - 1, j - 1]
            elif d2 <= d3:            best, bl = d2, Ln[i - 1, j]
            else:                     best, bl = d3, Ln[i, j - 1]
            D[i, j] = abs(a[i - 1] - b[j - 1]) + best; Ln[i, j] = bl + 1
    return D[n, m] / Ln[n, m]

# ---------------------------------------------------------------- pipeline
def build(data_dir):
    p = lambda f: os.path.join(data_dir, f)
    M = {}
    # Curls: Elizabeth good block, then bad block
    s = subject(load_optitrack(p("curls-5good-5bad.csv")), "Elizabeth")
    t, R, L = s["Time"].to_numpy(float), elbow_angle(s, "R"), elbow_angle(s, "L")
    g, b = (1, 15.5), (15.5, 25.5)
    M["Curls"] = (cut(t, R, L, windows(g, anchors(R, t, g, "trough", 1.0, 20))),
                  cut(t, R, L, windows(b, anchors(R, t, b, "trough", 0.8, 15))))
    # Push-ups: Elizabeth = good, Marianne = bad
    df = load_optitrack(p("five-push-ups.csv"))
    out = []
    for who, reg in (("Elizabeth", (1, 16.5)), ("Marianne", (1, 19))):
        s = subject(df, who)
        t, R, L = s["Time"].to_numpy(float), elbow_angle(s, "R"), elbow_angle(s, "L")
        out.append(cut(t, R, L, windows(reg, anchors(R, t, reg, "trough", 1.0, 30))))
    M["Push-ups"] = tuple(out)
    # Jumping jacks: good 4.5-16.5 s, bad 27.3-38 s (quiet stretch in between excluded)
    s = subject(load_optitrack(p("jumping-jack-5good-5bad.csv")), "Elizabeth")
    t, R, L = s["Time"].to_numpy(float), arm_raise_angle(s, "R"), arm_raise_angle(s, "L")
    g, b = (4.5, 16.5), (27.3, 38)
    M["Jumping jacks"] = (cut(t, R, L, windows(g, anchors(R, t, g, "peak", 0.6, 40))),
                          cut(t, R, L, windows(b, anchors(R, t, b, "peak", 0.6, 15))))
    return M

def analyze(M):
    rows, mats = [], {}
    for name, (good, bad) in M.items():
        reps, ng, n = good + bad, len(good), len(good) + len(bad)
        mat = np.zeros((n, n))
        for i in range(n):
            for j in range(i + 1, n):
                mat[i, j] = mat[j, i] = dtw(reps[i]["R"], reps[j]["R"])
        mats[name] = mat
        groups = {
            "Good vs Good": [mat[i, j] for i in range(ng) for j in range(i + 1, ng)],
            "Bad vs Bad": [mat[i, j] for i in range(ng, n) for j in range(i + 1, n)],
            "Good vs Bad": [mat[i, j] for i in range(ng) for j in range(ng, n)],
            "L vs R (good)": [dtw(r["L"], r["R"]) for r in good],
            "L vs R (bad)": [dtw(r["L"], r["R"]) for r in bad],
        }
        for k, v in groups.items():
            rows.append({"Movement": name, "Comparison": k, "N": len(v), "Mean": np.mean(v), "SD": np.std(v)})
    return pd.DataFrame(rows), mats

def plot(summary, mats, M, out_dir):
    fig, ax = plt.subplots(1, 3, figsize=(17, 5))
    colors = ["tab:green", "tab:red", "tab:purple", "tab:olive", "tab:orange"]
    for a, name in zip(ax, M):
        s = summary[summary.Movement == name]
        a.bar(s.Comparison, s.Mean, yerr=s.SD, color=colors, capsize=4)
        a.set_title(name); a.set_ylabel("mean DTW (deg / aligned step)"); a.tick_params(axis="x", labelsize=8)
    plt.tight_layout(); plt.savefig(os.path.join(out_dir, "dtw_summary_bars.png"), dpi=130); plt.close()

    fig, ax = plt.subplots(1, 3, figsize=(17, 5.5))
    for a, name in zip(ax, M):
        mat, ng = mats[name], len(M[name][0])
        n = len(mat); im = a.imshow(mat, cmap="viridis_r")
        lab = [f"G{i+1}" for i in range(ng)] + [f"B{i+1}" for i in range(n - ng)]
        a.set_xticks(range(n)); a.set_xticklabels(lab, fontsize=7, rotation=90)
        a.set_yticks(range(n)); a.set_yticklabels(lab, fontsize=7)
        a.axhline(ng - .5, color="w", lw=2); a.axvline(ng - .5, color="w", lw=2)
        a.set_title(f"{name}: DTW between every pair of reps"); plt.colorbar(im, ax=a, fraction=.046)
    plt.tight_layout(); plt.savefig(os.path.join(out_dir, "dtw_pairwise_heatmaps.png"), dpi=130); plt.close()

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default="."); ap.add_argument("--out-dir", default="results")
    a = ap.parse_args(); os.makedirs(a.out_dir, exist_ok=True)
    M = build(a.data_dir)
    for k, (g, b) in M.items(): print(f"{k}: {len(g)} good reps, {len(b)} bad reps")
    summary, mats = analyze(M)
    summary.round(2).to_csv(os.path.join(a.out_dir, "dtw_summary.csv"), index=False)
    plot(summary, mats, M, a.out_dir)
    print(summary.round(1).to_string(index=False))
