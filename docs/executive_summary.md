# Executive Summary: Motion-Capture Form Analysis and FMS Auto-Scoring

Dec 8, 2026

## Bottom line

The pipeline works end to end on two people's recordings, but its FMS scores are not yet validated. It turns raw OptiTrack motion-capture files into joint angles and positions, finds where exercise form breaks down, and scores three Functional Movement Screen (FMS) tests. It reproduces all four of Elizabeth's trainer scores (deep squat 2, leg raises 2 and 2, push-up 1), though several cutoffs were tuned on those scores. On Marianne, whose scores were not used for tuning, it matched 3 of 4 (the miss was her left leg raise: scorer 2, trainer 1), so 7 of 8 overall. That is encouraging, but eight scores from two people cannot establish accuracy. Proving it needs trainer scores for many more people, and a calibration tool is built and waiting for that data.

## What was built

A five-step pipeline takes raw capture files to a written decision, and every threshold sits in one place so it can be changed and checked.

1. **Clean.** Read the OptiTrack files (120 frames per second, positions in mm), fill short gaps and drop the first second of each file, which holds a calibration spike.
2. **Measure.** Turn bone positions into numbers a coach would recognise: elbow angle, arm-raise angle, thigh angle, how far an ankle reaches along the thigh, and how far the hips sit from the shoulder-to-ankle line.
3. **Segment.** Split each recording into reps or attempts.
4. **Analyse.** Compare rep shapes with dynamic time warping (DTW), find the rep where form changes, or apply the FMS scoring rubric.
5. **Decide.** Simple if-then rules turn the numbers into good or bad, or an FMS score of 1 to 3, with the reason for each decision written out.

## Key results

Form breakdown shows up clearly in the data, and the FMS scorer matched 7 of 8 trainer scores from two people.

| Phase | Data and method | Result |
| --- | --- | --- |
| Golf swing analysis | Three swings, 43-bone upper-body capture, about 16.8 s | Shoulders turned 85-98 degrees, hips 63-67 degrees, and shoulder-hip separation (X-Factor) peaked at 22-32 degrees. Swing 1 had the largest separation and was the smoothest; three swings are too few to say if that matters. |
| Good vs bad form (DTW) | Labeled good and bad sets of curls, push-ups and jumping jacks | Average DTW distance, good vs good compared with good vs bad, in degrees per step: push-ups 1.7 vs 7.3, jumping jacks 3.2 vs 17.8, curls 3.2 vs 13.6 (curls vary more). The code matched an independent DTW library on four test pairs. |
| Switch-point detection | Unlabeled sets for two people, capped at 10 reps | Form changed at rep 4 on jumping jacks (high confidence) and rep 5 on push-ups and curls (moderate to high) for one person. The rule matched the other person's remembered switch points on all three exercises. On earlier labeled files it found the curl and jumping-jack switches and raised no false alarm on good push-ups. DTW agreed on push-ups: first bad rep 5 and 6. |
| FMS auto-scorer | 12 recordings: overhead deep squat, active straight-leg raise (left and right), trunk-stability push-up | Matches all four of Elizabeth's trainer scores (squat 2, leg raises 2 and 2, push-up 1). On Marianne, 3 of 4 match (squat 1, right leg raise 2, push-up 1); the scorer gave her left leg raise a 2 and the trainer a 1. The squat, the push-up and Elizabeth's left leg raise land close to a cutoff and are flagged borderline. The one miss was not flagged. |

## How far to trust the results

The FMS results are preliminary: trainer scores exist for only two people, which gives eight labels and no 3s.

- The FMS cutoffs come from the rubric wording and standard anatomy, then were adjusted to fit those four scores. Some margins are smaller than the capture's measurement noise, such as the squat torso rule (0.7 degrees).
- The one miss, Marianne's left leg raise, is unexplained. Her ankle reached 0.70-0.76 of the way to the knee, lower than Elizabeth's right leg (0.78-0.86, scored 2), so no height cutoff separates them. Knee bend, resting-leg movement and pelvis motion did not explain it. The cutoffs were left unchanged rather than tuned to fit it.
- The switch-point thresholds were set by looking at the same sets they were tested on. The earlier labeled files were the fairer test.
- Pain (score 0) cannot be seen in motion data. The squat's dowel check and a combined left-right leg-raise score are not built.
- Only two people are in the data, so the results may not carry over to others.
- The calibration tool needs at least 8 trainer-scored people per movement and reports accuracy on people it was not tuned on. On made-up data with hidden cutoffs it recovered them, scoring 88% on new people.

## Next steps

The most valuable next step is more trainer-scored people.

1. Collect trainer scores for more people, covering 1s, 2s and 3s, and run the calibrator. As a rough guide, aim for 10 or more examples per score level per movement.
2. Ask the trainers which criterion cost each point below a 3, so the right measurements get fixed.
3. Ask the trainer what they saw on Marianne's left leg raise, the one miss, to decide whether a new measurement is needed.
4. Build the missing checks: squat dowel position, push-up hand position, and a combined left-right leg-raise score with an asymmetry flag.
5. Judge the code against trainer-to-trainer agreement on the same people, which is the fair bar for "as good as a human."
6. Keep a person reviewing borderline results and a random sample once the tool is in use.
