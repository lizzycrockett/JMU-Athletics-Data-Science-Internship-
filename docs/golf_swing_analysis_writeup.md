# Golf Swing Motion Capture Analysis — Elizabeth

## What was captured

Twenty reflective markers were placed over my upper body and tracked by an OptiTrack camera system at 120 frames per second while I performed three golf swings, with a pause between each. The system used those markers to solve a 43-bone skeleton model of my upper body, recording each bone's 3D position and rotation for every frame — about 16.8 seconds and 2,017 frames of data in total.

## Deliverable 1: `elizabethgolf_analyzed.xlsx` (the cleaned data)

**What it is:** The original export had cryptic multi-row headers and 453 tightly packed columns, plus small gaps where a marker was briefly blocked from camera view. This workbook renames every column in plain language, fills those short gaps by interpolating between the frames on either side, and labels every single frame with which of the three swings it belongs to (or "0" if I was standing still between swings).

**Why it matters:** Raw motion-capture exports aren't usable until they're organized this way. This is the "cleaning" step every motion analysis needs before you can chart or calculate anything from it. The workbook has four tabs: a ReadMe, a Summary of the key numbers, a trimmed Key Channels tab for quick use, and the Full Cleaned Data tab with every original sensor channel preserved.

## Deliverable 2: Segmenting the three swings (`01_segmentation.png`)

**What it shows:** Two stacked line charts — my torso's speed on top, both hands' speed below — across the full 16.8 seconds, with each swing highlighted in its own color.

**Insight:** Standing still produces almost no speed; swinging produces a sharp, unmistakable spike. That contrast is what let me automatically detect where each of the three swings starts and stops, without watching the video frame by frame. Every swing shows the same two-hump pattern — a smaller hump (backswing) followed by a bigger, sharper one (downswing and impact) — and my two hands track each other almost perfectly, which is a good sign the marker tracking was clean and reliable.

## Deliverable 3: Shoulder/hip rotation and X-Factor (`02_rotation_xfactor.png`)

**What it shows:** How far my shoulders and hips rotated (in degrees) away from my starting address position, plus a second panel showing the **X-Factor** — the angular gap between my shoulder rotation and my hip rotation at every instant.

**Why these two:** Rotation angle and X-Factor are two of the most established measurements in golf swing biomechanics. X-Factor in particular is widely studied because it represents the "coil" or stretch between the upper and lower body that a swing generates and then releases — often linked to swing power.

**Insight:** My shoulders turned about 85–98° and my hips about 63–67° across the three swings, both realistic ranges for a golf swing. My X-Factor (shoulder-hip separation) peaked between 22° and 32°, again in a realistic range for these kinds of studies. My first swing had the largest separation (32°) of the three, while swings two and three were close to each other — a plausible sign of settling into a repeatable pattern after the first rep.

## Deliverable 4: Comparing swing "smoothness" (`03_swing_comparison.png`)

**What it shows:** All three swings' hand-speed curves stretched onto the same 0–100% timeline so their shapes can be compared directly, side by side.

**Why smoothness instead of video:** The assignment asked whether one swing looks "smoother" than another, and how the mocap data might be compared to video. Since I didn't provide a video for this pass, I answered the same question numerically using **jerk** — the rate at which acceleration changes, which is the standard way motor-control researchers quantify how smooth or abrupt a movement is. A lower amount of jerk means a smoother motion.

**Insight:** Swing 1 scored as the smoothest of the three, with swings 2 and 3 slightly jerkier but similar to each other. This lines up with the X-Factor finding above — both point toward my first swing being a bit different from (and arguably more "wound up" than) the two swings that followed. If a video were added later, the two datasets could be lined up using a shared, visually obvious event — like the moment of impact — as a common timestamp, then played side by side to see whether the eye agrees with what the jerk numbers say.

## Bottom line

The three swings were highly repeatable in timing, shoulder/hip rotation, and hand speed, with the clearest outlier being swing 1, which showed slightly more shoulder-hip separation and a smoother motion profile than swings 2 and 3. This is a normal pattern in short data-collection sessions and worth mentioning as a limitation: three reps is not enough to say confidently whether that first-swing difference is meaningful or just natural variation.
