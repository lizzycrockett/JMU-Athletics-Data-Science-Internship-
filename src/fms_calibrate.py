#!/usr/bin/env python3
"""
FMS threshold calibrator: learns the cutoffs in fms_scorer.py from people who HAVE trainer scores.

    python fms_calibrate.py <folder of csvs for many people> --known known_scores.json --out calib [--min-people 8]
    python fms_calibrate.py --selftest            # checks the calibrator itself on made-up data

known_scores.json has one entry per person:  {"Name": {"squat": 2, "leg_raise_left": 2, "leg_raise_right": 2, "push_up": 1}, ...}

How it decides (plain language):
  1. Measure every labeled person's recordings once (the slow part).
  2. For each movement, try many combinations of cutoffs (a grid). Count how many people each combination scores the
     same as the trainer. Keep the best.
  3. If several combinations tie, pick the one closest to the current cutoffs (do not wander without evidence).
  4. HONESTY CHECKS, all printed in the report:
       - "cross-validated accuracy": for each person, re-learn the cutoffs WITHOUT them, then score them. This is the number
         that tells you how it would do on a new person. In-sample accuracy alone is flattering and should not be trusted.
       - a baseline: how often you would be right by always guessing the most common trainer score.
       - it REFUSES to calibrate a movement with too few people or only one score level (not enough evidence).
Writes calibrated_thresholds.json (use with:  python fms_scorer.py <folder> --thresholds calib/calibrated_thresholds.json)
and calibration_report.md.
"""
import argparse, itertools, json, os, sys
from collections import Counter
import numpy as np
import fms_scorer as F

GRIDS = {
    "squat": {"SQ_FEMUR_ABOVE_HORIZ_MAX_DEG": [0, 1, 2, 3, 4, 5, 7, 10, 15],
              "SQ_TORSO_MINUS_SHIN_MAX_DEG": [-5, -2, -1, 0, 1, 2, 3, 5, 8, 10],
              "SQ_KNEE_WIDTH_RATIO_MIN": [0.70, 0.75, 0.80, 0.85, 0.90, 0.95]},
    "leg_raise": {"LR_ASIS_ABOVE_HIP_MM": list(range(0, 151, 10)),
                  "LR_REST_LIMB_MAX_LIFT_MM": [20, 30, 50, 75, 100]},
    "push_up": {"PU_MIN_CHEST_RISE_MM": [150, 200, 250, 300, 350],
                "PU_MAX_HIPS_LAG_S": [0.05, 0.10, 0.15, 0.20, 0.30, 0.40],
                "PU_MAX_HIP_OFFSET_MM": [40, 60, 75, 100, 125, 150]},
}
def family(mv): return "leg_raise" if mv.startswith("leg_raise") else mv

def n_correct(examples, params):
    """How many examples this set of cutoffs scores exactly like the trainer."""
    F.T.update(params)
    return sum(F.score_group(mv, att)[0] == label for _, mv, att, label in examples)

def fit(examples, grid, defaults):
    """Grid search; ties go to the combination closest to the defaults."""
    names = list(grid); span = {k: (max(v) - min(v)) or 1 for k, v in grid.items()}
    best, best_acc, best_dist = None, -1, None
    for combo in itertools.product(*[grid[k] for k in names]):
        p = dict(zip(names, combo)); acc = n_correct(examples, p)
        dist = sum(abs(p[k] - defaults[k]) / span[k] for k in names)
        if acc > best_acc or (acc == best_acc and dist < best_dist):
            best, best_acc, best_dist = p, acc, dist
    return best, best_acc

def calibrate(store, known, min_people=8):
    defaults = dict(F.T); report, new_T = {}, {}
    for fam, grid in GRIDS.items():
        ex = []
        for (who, mv), att in store.items():
            lab = known.get(who, {}).get(mv)
            if family(mv) == fam and lab in (1, 2, 3): ex.append((who, mv, att, lab))
        people = sorted({e[0] for e in ex}); labels = Counter(e[3] for e in ex)
        r = dict(people=len(people), examples=len(ex), label_counts=dict(sorted(labels.items())))
        if len(people) < min_people or len(labels) < 2:
            r["status"] = (f"NOT calibrated: needs at least {min_people} labeled people and at least 2 different score levels "
                           f"(have {len(people)} people, levels {sorted(labels)}). Default cutoffs kept.")
            report[fam] = r; continue
        F.T.update({k: defaults[k] for k in grid})
        r["accuracy_default_cutoffs"] = n_correct(ex, {k: defaults[k] for k in grid}) / len(ex)
        params, acc = fit(ex, grid, defaults)
        r["accuracy_after_calibration_in_sample"] = acc / len(ex)
        r["baseline_always_guess_most_common"] = max(labels.values()) / len(ex)
        # leave-one-person-out: the honest estimate for a NEW person
        if len(people) >= 3:
            hit = tot = 0
            for p in people:
                train = [e for e in ex if e[0] != p]; test = [e for e in ex if e[0] == p]
                pp, _ = fit(train, grid, defaults); hit += n_correct(test, pp); tot += len(test)
            r["accuracy_new_person_cross_validated"] = hit / tot
        F.T.update(params)
        conf = Counter((e[3], F.score_group(e[1], e[2])[0]) for e in ex)
        r["confusion_trainer_vs_code"] = {f"trainer {a} -> code {b}": c for (a, b), c in sorted(conf.items(), key=str)}
        r["status"] = "calibrated"; r["thresholds"] = params; new_T.update(params)
        report[fam] = r
    F.T.update(defaults)
    return new_T, report

def write_report(new_T, report, out):
    os.makedirs(out, exist_ok=True)
    json.dump({"thresholds": new_T, "report": report}, open(os.path.join(out, "calibrated_thresholds.json"), "w"), indent=1)
    md = ["# Calibration report\n"]
    for fam, r in report.items():
        md.append(f"## {fam}\n- people: {r['people']}, examples: {r['examples']}, trainer score counts: {r['label_counts']}\n- status: {r['status']}")
        for k in ("accuracy_default_cutoffs", "accuracy_after_calibration_in_sample", "accuracy_new_person_cross_validated", "baseline_always_guess_most_common"):
            if k in r: md.append(f"- {k.replace('_', ' ')}: {r[k]:.0%}")
        if "thresholds" in r: md.append(f"- chosen cutoffs: {r['thresholds']}")
        if "confusion_trainer_vs_code" in r: md.append(f"- trainer vs code: {r['confusion_trainer_vs_code']}")
        md.append("")
    open(os.path.join(out, "calibration_report.md"), "w").write("\n".join(md)); print("\n".join(md))

def selftest():
    """Make 40 pretend people whose 'trainer' follows hidden cutoffs (femur<=6, torso<=2, knee>=0.8), then check that the
    calibrator recovers them and that its cross-validated accuracy is high. Tests the CODE, not the science."""
    rng = np.random.default_rng(0); store, known = {}, {}
    def attempt():
        return dict(femur_above_horizontal_deg=rng.uniform(-10, 20), torso_minus_shin_deg=rng.uniform(-30, 15),
                    knee_to_ankle_width=rng.uniform(0.7, 1.1), torso_lean_deg=0, shin_lean_deg=0, hip_drop_mm=0)
    ok = lambda m: m["femur_above_horizontal_deg"] <= 6 and m["torso_minus_shin_deg"] <= 2 and m["knee_to_ankle_width"] >= 0.8
    for i in range(40):
        a = {"standard": attempt(), "heels_raised": attempt()}
        store[(f"P{i}", "squat")] = a; known[f"P{i}"] = {"squat": 3 if ok(a["standard"]) else 2 if ok(a["heels_raised"]) else 1}
    new_T, rep = calibrate(store, known, min_people=8)
    r = rep["squat"]; print("labels", r["label_counts"]); print("chosen", r["thresholds"])
    print(f"in-sample {r['accuracy_after_calibration_in_sample']:.0%}, new-person {r['accuracy_new_person_cross_validated']:.0%}")
    assert r["accuracy_new_person_cross_validated"] >= 0.85, "calibrator is not recovering the hidden rule"
    print("SELFTEST PASSED")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", nargs="?"); ap.add_argument("--known"); ap.add_argument("--out", default="calib")
    ap.add_argument("--min-people", type=int, default=8); ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest: return selftest()
    if not (a.folder and a.known): sys.exit("Need a folder of csvs and --known known_scores.json")
    store, log = F.collect(a.folder); print("\n".join(log), "\n")
    new_T, report = calibrate(store, json.load(open(a.known)), a.min_people)
    write_report(new_T, report, a.out)

if __name__ == "__main__":
    main()
