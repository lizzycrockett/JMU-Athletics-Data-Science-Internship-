# How the FMS scorer thinks (plain language)

Run: `python fms_scorer.py <folder of csv files> --known known_scores.json --out results`
Needs: python3, numpy, pandas, scipy. Output: `results/fms_scores.csv` (one row per person per movement) and `results/decision_trail.md` (every number and every pass/fail behind each score).

## Step 1: Load and clean
- Read the OptiTrack CSV (7 header rows, 120 fps, mm, Y = up). Keep only bone positions.
- Fill short gaps by straight-line interpolation (these files have none).
- **Drop the first 1.0 s.** Every file starts with a spike or the person still getting into place.

## Step 2: Work out who and which movement
- **Who:** the skeleton whose name appears in the filename. Needed because the leg-raise files hold a second skeleton (Marianne walking or frozen). If no name matches, use the skeleton that moves most.
- **Which movement:** filename keywords first (squat / leg-raise / push). The data confirms it independently:
  - standing the whole time and hips drop > 15 cm -> squat
  - lying and a foot rises above 60 cm -> leg raise
  - lying/planking, chest rises, feet stay low -> push-up
  On all 12 files the filename and the data agreed. A disagreement is printed with `!!`.
- **Attempt type:** "mod" in the filename = the second attempt (heels raised for the squat, easier hand position for the push-up). Left/right leg is read from the filename, or from which foot rises higher.

## Step 3: Measure, then score (rubric wording -> a number)
**Overhead deep squat** (measured at the lowest hip moment). Score 3 if the standard attempt is clean, 2 if only the heels-raised attempt is clean, else 1.
- femur (hip-to-knee) no more than 3 deg above horizontal
- torso lean no greater than shin lean ("parallel or more vertical")
- knee gap at least 85% of ankle gap (knees not caving in)

**Active straight-leg raise.** Where does the raised ankle end up along the resting thigh (0 = hip joint, 1 = knee line)? Resting leg must stay within 5 cm. Best raise counts.
- 3 if at or before mid-thigh (cutoff 0.44: halfway between the ASIS, about 5 cm above the hip joint, and the knee)
- 2 if between mid-thigh and the knee line; 1 if below the knee line or the resting leg moved

**Trunk-stability push-up.** Score 3 if a clean lift in the standard hand position, 2 if clean only in the easier position, else 1. A lift is clean if all hold:
- chest rises at least 25 cm
- hips reach half-height no more than 0.15 s after the chest
- hips stay within 7.5 cm of the straight shoulder-to-ankle line

## What is rubric and what is tuned (be upfront about this in any write-up)
- **From the rubric wording / anatomy:** the structure above, the 3 / 2 / 1 ladder, the 0 / 1 landmark positions.
- **Tuned using Elizabeth's four trainer scores (squat 2, leg raises 2/2, push-up 1):** the 0.44 leg-raise cutoff (the plain mid-thigh 0.5 was a knife edge for her left leg), the squat torso rule with zero tolerance (her standard squat fails it by only 0.7 deg), and the push-up hip-lag and hip-offset limits.
- **Pure guesses, unvalidated:** knee-width ratio 0.85, resting-leg 5 cm limit, chest rise 25 cm.
- The code reproduces all four of Elizabeth's scores, but that is by construction, not proof. Several decisions rest on margins smaller than the noise of the capture (squat torso 0.7 deg, push-up lag 0.11 s vs 0.15 s). The script marks those results **borderline**.

## Limits
- Score 0 (pain) cannot be seen in motion data and is never assigned.
- The squat's "dowel over feet" criterion is not implemented.
- Trainer scores exist for two people (eight scores, no 3s). Cutoffs were tuned on Elizabeth's four; Marianne's four were the first untouched test: 3 of 4 matched. The miss was her left leg raise (scorer 2, trainer 1). The measured ankle height (0.70-0.76 of the way to the knee) was lower than Elizabeth's right leg (0.78-0.86), which the trainer scored 2, so no height cutoff separates them. Knee straightness, resting-leg movement and pelvis motion did not explain it either. The cutoffs were deliberately not changed to force a match.
- It uses joint centres, not the skin landmarks a trainer looks at, so expect small offsets.

## How to improve it
Add trainer scores to `known_scores.json` (same format) and re-run: the `match` column shows where the rules disagree with the trainer, and all thresholds sit in one dictionary (`T`) at the top of `fms_scorer.py`.

## Calibration (fms_calibrate.py): learning the cutoffs from trainer-scored people
`python fms_calibrate.py <folder> --known known_scores.json --out calib --min-people 8`, then
`python fms_scorer.py <folder> --thresholds calib/calibrated_thresholds.json`.
- For each movement it tries many cutoff combinations and keeps the one that matches the trainer most often (ties go to the cutoffs closest to the current ones).
- The number to trust is **accuracy on a new person**: for each person it re-learns the cutoffs without them, then scores them. In-sample accuracy flatters.
- It also prints the accuracy of always guessing the most common score. If the code is not clearly better than that, it has learned nothing.
- It refuses to calibrate a movement with fewer than 8 labeled people or only one score level.
- `python fms_calibrate.py --selftest` checks the calibrator itself on made-up people with hidden cutoffs (it recovers them: 98% in-sample, 88% on new people).
