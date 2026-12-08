# Data

The motion-capture recordings are not included in this repository. They are OptiTrack Motive CSV exports of identifiable people, so they stay out of version control unless the participants and the supervisor have approved sharing.

To run the scorer on your own recordings, put the CSV files in a folder and follow the file-naming rules in the main README (`<person>-<movement>.csv`, for example `jordan-overhead-deep-squat.csv`). Then run:

```
python src/fms_scorer.py path/to/csv_folder --out results
```
