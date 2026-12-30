# Testing ClassSense

Run commands from the repository root in Windows PowerShell. Use a disposable checkout for failure tests. GUI checks open windows and need an interactive Windows desktop.

## First pass

```powershell
$python = '.\venv\Scripts\python.exe'
& $python -B -X utf8 -m unittest discover -s tests
.\Practice-Day-2.cmd --check
```

The practice test drives a simulated DBMS lecture with two feeds. It covers a frozen frame, a total outage, recovery and report generation. It doesn't open a camera or send email.

To isolate one failure, run the relevant file with discovery. For example, this checks the timing boundary, camera order and incomplete schedule metadata.

```powershell
& $python -B -X utf8 -m unittest discover -s tests -p test_schedule_coverage.py -v
```

## Pick the check that matches the change

Each script below runs from the checkout with `& $python -B -X utf8 scripts\<name>.py`. Run the corresponding launcher from the installation folder when testing a package, or use `.\runtime\python.exe` there. The unit tests are in the source checkout.

| Area | Scripts | Failure to look for |
| --- | --- | --- |
| Register and import | `check_register_gui.py`, `check_register_tools.py` | Wrong division, lost leading zero, partial import, stale selection |
| Backup and restore | `check_class_backup.py` | Count or reference changes after restoring a 200-profile sample |
| Lecture recovery | `check_recovery.py`, `check_draft_review.py` | Duplicate reports, wrong roster, lost images, unreadable draft blocking other lectures |
| Evidence | `check_result_review.py`, `check_saved_review.py` | Stale boxes, wrong student after filtering, names exposed on the privacy cover |
| Files and retention | `check_reports.py`, `check_retention.py` | Deleting an unrelated file or acting on a stale confirmation |
| Navigation | `check_keyboard.py`, `check_navigation.py`, `check_settings.py` | Lost focus, edits discarded, shortcuts firing behind a dialog |
| Display | `check_board.py`, `check_display.py` | Clipped controls, unreadable status or clock at a supported scale |
| Whole app | `smoke_gui.py` | Detector, enrollment, lecture, report or expression failure with the installed models |

## Register and recovery cases

1. Register A / 01 and B / 01. Search `=01 @B`. Only B should match. Import the original file again and confirm the student count stays fixed.
2. Change one name for an existing division and roll. Add a valid new row in the same file. Verify the conflict blocks the entire import.
3. Save five references, create a backup, then change the roster. Restore the backup in the disposable register. Check the student IDs and photos before reopening a saved roster.
4. Save six checkpoints. Interrupt the test process between writes. Recover once and check the DOCX, TXT and score CSV against the lecture labels. Check that the earlier draft is gone.
5. Repeat with a failed photo transfer. No partial report should survive a handled error. After retry there should be one history entry. Check omitted photos through the app.
6. Age the test records past 15 days. Check that expired photos can't be reopened and that cancelling cleanup leaves the files alone.

The regression cases live in `tests/test_register_lifecycle.py`, `tests/test_draft_register.py`, `tests/test_compact_report.py` and `tests/test_retention_preview.py`. These tests create their own temporary data.

## Workflow timing

```powershell
$run = Join-Path 'previews' ("workflow-" + [guid]::NewGuid())
& $python -B -X utf8 scripts\check_workflow.py --rounds 6 --output $run
```

The script creates the output directory, so pass a new path. It alternates two 100-student rosters, starts a lecture, saves the report and locates the disputed roll. Inspect `times.json` alongside `started.png`, `lectures.png` and `evidence.png`. The scripted inputs exclude human reading and typing. Use the [trial sheet](TEACHER_TRIAL.md) for an observed session.

## Recognition experiments

Install the [local weights](DEPLOYMENT.md#model-files) first. These launchers use temporary galleries and the bundled scikit-image astronaut photo. Each launcher runs in Light mode.

```powershell
.\Benchmark Light.cmd --check
.\Run Experiments.cmd --check
```

The benchmark measures CPU time and process memory. Its classroom image repeats one sample face 12 times. Shortlist timings exclude detection and embedding. Compare runs on the same hardware and record the thread count.

The experiment runner prints the new trial folder. Open `report.html` there. The input manifest is in `src/core/experiment_manifest.py`. Each synthetic roster has 100 students. S000–S079 are present and S080–S099 are absent.

| Seeds | Experiment | Detailed results | Summary |
| --- | --- | --- | --- |
| 401–412 | Checkpoint count, gallery and rule | `trials.csv` | `summary.csv` |
| 901–924 | Returning visitor at one, two or six checkpoints | `validation_trials.csv` | `validation.csv` |
| 1801–1840 | Lookalikes with varying outside enrollment | `visitor_trials.csv` | `visitors.csv` |
| 2101–2140 | Mixed and consistent enrollment photos | `support_trials.csv` | `support.csv` |

The four detailed CSVs contain 680 comparison rows. Several rows reuse the same students and probes. Don't add their denominators.

### Face size and image quality

Run the experiment command above, then open **Face size** in the desktop experiment window. The ninth CSV, `images.csv`, retains the 33 original stress measurements. New runs append 56 rows with a populated `target_px`. The desktop hides this view for older runs. The HTML report includes a width summary and the individual measurements.

- Seven widths (8, 12, 16, 24, 40, 64 and 88 px) each get four separate transforms. Blur uses σ 1.5 px after resizing. Exposure multiplies pixel values by 0.35 or 1.6 with saturation. The clear view uses neither change.
- For each pair, check that `frame_sha256` matches. Only Fast and Balanced are compared here. Both see the same pixels and use the same single-source reference.
- `projected_px` is the box width after rounding the resized frame dimensions. `detected_px` is the measured box width, blank if there was no box with at least 0.30 intersection over union against the projected box.
- `detections` and `usable` count the whole frame. `target_detected` and `target_embedded` refer to the overlapping face. Quality rejection, unknown identity and a missing box are different outcomes. A usable embedding alone cannot establish attendance.

The source is one photograph. Pixel widths do not establish physical distance or accuracy in a real classroom. The active attendance policy is unchanged.

### Verify a saved run

Use the path printed by the runner. This example selects the most recent trial by folder name.

```powershell
$trial = Get-ChildItem .\experiments -Directory -Filter 'trial-*' |
    Sort-Object Name -Descending | Select-Object -First 1
& $python -B scripts\experiments.py --verify $trial.FullName
& $python -B scripts\experiments.py --verify $trial.FullName --check-models
```

The first command checks the HTML, nine CSVs and settings in `conditions.json`. The second compares installed model files against the saved checksums. It requires a run with a settings checksum. Neither reruns inference. A changed file, an unexpected file or an incomplete folder can fail verification. Keep notes outside the trial folder.

The runner compares model files before loading and after inference. If they differ, it stops before publishing. A missing optional stability predictor is recorded as disabled. A present but unreadable predictor stops the experiment. These checks detect accidental changes. Someone able to replace both results and checksums could still alter the record.

## Score an independent roll call

Start with the command-line export below. A roll call from **Lecture analysis → Compare** belongs in **Score completed CSV** in that same screen. The two formats have different columns.

Use an approved test lecture. Export the latest session or add `--session` followed by its report filename without the extension. Use fresh filenames and keep the original export untouched.

```powershell
& $python scripts\evaluate.py --export data\trial.csv
Copy-Item data\trial.csv data\review.csv -Confirm
```

Fill only the `actual` column of the copy with `Present` or `Absent` from an independent roll call. Keep identifiers as text. Sorting complete rows is fine. Never infer a label from the app's prediction.

```powershell
& $python scripts\evaluate.py --score data\review.csv --against data\trial.csv
```

The comparison checks keys, row coverage, proposals and observation counts. It can't tell whether the independent labels are correct. Without `--against`, the scorer warns that coverage is unchecked.

Measure one student per lecture. Precision is correct automatic marks divided by all automatic marks. Recall is correct automatic marks divided by all students actually present. Both Review and Not detected reduce automatic recall for a present student. Report false marks and unresolved cases as counts alongside rates.

## Try a different stability predictor

Use a permitted local image set with one directory per person and one face per image. The training script needs at least two identities. Install its extra dependencies with \`& $python -m pip install -r requirements-training.txt\`. Write the result to a new candidate directory so the installed weights remain unchanged.

```powershell
& $python -B scripts\train_stability.py "C:\datasets\portraits" --output build\candidate
```

Replace the example path with the dataset root. The script refuses a candidate that fails to beat the constant baseline. Review `experiment.json` before considering a change to `models/quality`.

## Clean up

- Close report viewers before exiting a rehearsal. Temporary galleries are removed on normal exit.
- Keep the original eleven files for a run you intend to cite. Remove unused trial folders and screenshots when finished. Check custom output paths as well.
- After a forced shutdown, check for incomplete `.pending-` folders once the runner has exited.
- Delete private roll-call CSVs and working copies at the end of their approved review period. Lecture cleanup doesn't manage them, mail attachments or backups.

## Regional camera checks

1. Run the two-camera practice launcher. Choose **Dim left seats** before opening the preview. Check framing and confirm both A1 and C1 warn about low light. Select A4 for comparison.
2. With the map focused, press **N** to cycle through warnings. Resume the preview, choose **Both live** and check again. Select A1 and confirm the low light count drops from 1 to 0.
3. Resume and choose **Camera 2 offline**. Check again. Only camera 1 should have a map. Reconnect camera 2 and check that its first result has no comparison.
4. In a saved lecture, open **Coverage**. Select a flagged square and use **First warning** and **Next warning**. Verify the times against the capture order. Step back with **Previous** and use **Summary** to restore the totals.
5. Switch to a different camera. Check that the earlier warning time disappears. A region without measurements should have no warning navigation. No detections cannot establish that seats were empty.

The shorter face side must reach 12 pixels. The detector score must reach 0.30 and landmarks must be available and finite. The existing Laplacian variance cutoff is 20. For faces large and reliable enough to inspect, a mean grayscale value below 50 or above 210 triggers advice only. These are image heuristics. Lighting, skin tone, camera processing and background pixels can affect the estimate.

A cause recurs when it affects at least half of the detections in a region at three or more distinct checkpoints and those checkpoints form a majority of the observed points there. The older rule for repeated low usability still applies even if the causes differ.

```powershell
.\venv\Scripts\python.exe -B -m unittest discover -s tests -p test_region_quality.py
.\venv\Scripts\python.exe -B scripts/check_controls.py
.\venv\Scripts\python.exe -B scripts/check_saved_review.py
.\venv\Scripts\python.exe -B scripts/smoke_gui.py
```

The tests use synthetic crops, a bundled photograph and temporary registers. No camera credentials or real classroom images are required.

## Extended lecture rehearsal

Run `python -B scripts/check_long_lecture.py` with the Windows project environment. The clock advances by 90 seconds per checkpoint. The test generates 240 full HD JPEGs, saves them in a temporary encrypted draft, closes the lecture, recovers it and exports a report. It checks every photo digest and all 200 proposals. One student appears on both cameras only once and must stay in Review.

Working set samples include a separate synthetic 512-value vector for each strong detection. The elapsed time is accelerated. This exercises storage and recovery without a camera, continuous inference or a three-hour wall-clock delay.
