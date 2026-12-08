[README (1).md](https://github.com/user-attachments/files/36066564/README.1.md)
# Motion-Capture Form Analysis and FMS Auto-Scoring

Python tools that turn raw OptiTrack motion-capture exports into plain measurements (joint angles, rep boundaries, positions) and use them to judge movement quality: when form breaks down during a set of exercises, and what score a trainer would give on three Functional Movement Screen (FMS) tests.

Status: **preliminary research code** built during a sports-science internship. It is rule-based, it matched 7 of 8 trainer scores from two people, and it has **not** been validated on a larger group. See [Limitations](#limitations).

## What is in here

| Phase | What it does | Main output |
|---|---|---|
| 1. Golf swing analysis | Cleans a 43-bone upper-body capture, segments three swings, measures shoulder/hip rotation, X-Factor and smoothness | Cleaned workbook, charts, write-up |
| 2. Good vs bad form (DTW) | Segments curls, push-ups and jumping jacks into reps, then uses dynamic time warping to measure how different good and bad reps are | `recreate_dtw_analysis.py`, charts |
| 3. Switch-point detection | Finds the rep where a person's form changed from good to bad, with a simple per-exercise rule | `decision_rule.py`, charts |
| 4. FMS auto-scorer | Scores the overhead deep squat, active straight-leg raise and trunk-stability push-up from capture files, with a reason for every score | `fms_scorer.py`, Colab notebook |
| 5. FMS calibrator | Learns the scoring cutoffs from many trainer-scored people and reports accuracy on people it was not tuned on | `fms_calibrate.py` |

## Results at a glance

- **Golf:** across three swings, shoulders turned about 85-98 degrees, hips about 63-67 degrees, and X-Factor (shoulder-hip separation) peaked at 22-32 degrees.
- **Push-up DTW:** each rep is scored by its DTW distance from the first three (good) reps. A rep counts as different when its distance exceeds twice the good-vs-good baseline. This flagged rep 5 as the first bad rep for Marianne and rep 6 for Elizabeth, matching the rep-level analysis.
- **Switch points:** Marianne's form changed at rep 5 on curls, rep 5 on push-ups and rep 4 on jumping jacks. The same rule recovered Elizabeth's remembered switch points. On earlier labeled recordings it found the curl and jumping-jack switches and raised no false alarm on good push-ups.
- **FMS scorer:** reproduces all four of Elizabeth's trainer scores (squat 2, leg raises 2 and 2, push-up 1); several cutoffs were tuned on those four, so that is a consistency check, not proof. On Marianne, whose trainer scores were not seen when the scorer was run, it matched 3 of 4 (squat 1, right leg raise 2, push-up 1 correct; left leg raise predicted 2, trainer gave 1). Overall 7 of 8. Eight scores from two people is too few to estimate accuracy.

## Quick start

### Option A: Google Colab (no installation)
1. In Colab, choose File > Upload notebook and select `notebooks/fms_scorer_colab.ipynb`.
2. Run the cells in order. When asked, upload your motion-capture `.csv` files (or one `.zip` of them).
3. The results table and a step-by-step decision trail are shown and downloaded.

### Option B: command line
```bash
pip install numpy pandas scipy matplotlib
python src/fms_scorer.py path/to/csv_folder --out results
```
Optional: add `--known known_scores.json` to compare against trainer scores, or `--thresholds calib/calibrated_thresholds.json` to use calibrated cutoffs.

Outputs: `results/fms_scores.csv` (one row per person per movement, with a clear/borderline flag) and `results/decision_trail.md` (every measurement and pass/fail behind each score).

## Input data

- OptiTrack Motive CSV exports (7 header rows, 120 fps, positions in mm, Y axis up). Files that are not Motive exports are skipped with a message.
- The person and movement are read from the **filename**, and checked against the data. Include the person's name (matching the skeleton name in the file), then `squat`, `leg-raise-left`/`leg-raise-right` or `push-up`, and put `mod` in the name for the second attempt (heels raised for the squat, easier hand position for the push-up). Example: `sam-overhead-deep-squat-modified.csv`.
- Trainer scores, if available, go in `known_scores.json`:
  ```json
  {"Name": {"squat": 2, "leg_raise_left": 2, "leg_raise_right": 2, "push_up": 1}}
  ```

## How the FMS scoring works (short version)

| Test | What is measured | Score logic |
|---|---|---|
| Overhead deep squat | At the lowest point: thigh angle versus horizontal, torso lean versus shin lean, knee gap versus ankle gap | 3 if the standard attempt is clean; 2 if only the heels-raised attempt is clean; else 1 |
| Active straight-leg raise | Where the raised ankle lands along the resting thigh (0 = hip, 1 = knee); resting leg must stay still | 3 if at or before mid-thigh; 2 if between mid-thigh and knee; 1 if below the knee line |
| Trunk-stability push-up | Chest rise, how far the hips lag behind the chest, how far the hips sit from the shoulder-ankle line | 3 if clean in the standard hand position; 2 if clean only in the easier position; else 1 |

Every threshold lives in one dictionary at the top of `fms_scorer.py`. Full reasoning is in `docs/` (see `HOW_IT_DECIDES.md`).

## Limitations

- Trainer scores exist for only **two people** (eight labels, no 3s). Cutoffs are from the FMS rubric wording plus standard anatomy, then nudged to fit Elizabeth's four scores; Marianne's four were the first untouched test. Some rest on margins smaller than capture noise.
- The scorer flags results close to a cutoff as **borderline**. Treat those as needing human review.
- A pain score (0) cannot be detected from motion data and is never assigned.
- The squat's dowel-over-feet criterion is not implemented, and left and right leg raises are scored separately with no combined score or asymmetry flag yet.
- Joint centres from the capture system are used, not the skin landmarks a trainer looks at, so small offsets are expected.
- The calibrator refuses to run with fewer than 8 trainer-scored people (or one score level) per movement. Its cross-validated accuracy, not its in-sample accuracy, is the number to trust.

## Roadmap

1. Collect trainer scores for more people, covering 1s, 2s and 3s, and run the calibrator.
2. Ask trainers which criterion cost each point, to target the right measurements.
3. Add the dowel check, hand-position check and a combined left-right score with an asymmetry flag.
4. Compare code-vs-trainer agreement with trainer-vs-trainer agreement as the "good enough" bar.
5. Keep a human spot-check on borderline results and a random sample once the tool is in use.

## Repository layout

```
README.md
docs/        executive summary, methods and decision log, limitations, roadmap
src/         fms_scorer.py, fms_calibrate.py, decision_rule.py, recreate_dtw_analysis.py
notebooks/   fms_scorer_colab.ipynb
results/     charts and example outputs
data/        README only (recordings are not included, see below)
```

## Data and privacy

The recordings are body-motion data of identifiable people, and the trainer scores are personal results. They are **not** included in this repository. Anyone adding data should have the participants' and the lab's permission first.

## Author and license

Author: Liz Crockett. License: [to be added].
