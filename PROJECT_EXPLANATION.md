# How ClassSense decides who needs review

A camera can see the same student twice in a second. Two cameras can see that student at the same time. ClassSense treats both as one observation if they belong to the same checkpoint.

That distinction is why the app stores a lecture, its checkpoints and their camera views separately. It also lets us try a different attendance rule on the same evidence without rerunning the detector.

## From camera frame to roster entry

| Stage | Code | Result |
| --- | --- | --- |
| Schedule | `src/core/capture_schedule.py` | A due slot or an extra manual checkpoint, timed with a monotonic clock |
| Capture | `src/tabs/live_capture_tab.py`, `src/core/frame_history.py` | Fresh frames, missing cameras and repeated feed warnings |
| Detection and alignment | `src/core/inference.py`, `src/face_recognition_module.py` | SCRFD boxes and landmarks mapped back to the full image |
| Matching | `src/core/database.py`, `src/core/quality.py` | ArcFace embeddings, ranked roster candidates and support checks |
| Attendance | `src/core/attendance.py` | One proposal and a checkpoint count for each student |
| Recovery and export | `src/core/history.py`, `src/core/report_links.py`, `src/report_generator.py` | A saved lecture, compact Word report, text roster and technical CSV |

**Fast** searches the full frame. **Balanced** also searches configured regions or overlapping tiles on large frames. The detector can return multiple boxes for one face across those regions. ClassSense removes overlaps before matching. A low-detail crop can fail the quality check even when the detector found a face.

The recognizer maps an aligned face to a 512-dimensional vector. Enrollment stores five original references per student. The default gallery score averages the top three cosine similarities. The matcher needs the winner and runner-up because a high score alone can hide a near tie.

## Read a match

The defaults live in `Policy` in `src/core/attendance.py`. Apply the checks in order. The numbers below are cosine scores, so a score of 0.65 doesn't mean a 65% chance of being right.

| Condition | Initial decision |
| --- | --- |
| No eligible candidate or best score below 0.35 | Unknown |
| Runner-up within a gap smaller than 0.05 | Ambiguous |
| Best score at least 0.35 and below 0.50 | Review |
| Best score at least 0.50 and below 0.65 | Probable |
| Best score at least 0.65 | Strong |

For example, 0.72 against 0.70 is ambiguous. A score of 0.61 against 0.49 is probable. If two faces in one view claim the same student, the conflict check can withhold both observations. An optional semester check can also flag a competing identity outside the roster. It can't identify a visitor who has no reference in the register.

### Calibrating the match cutoff

In Settings, choose **Estimate match threshold from labelled CSV**. This file describes pairs of faces. It has columns `label,score`, with `genuine` for the same person and `impostor` for different people. Keep both groups represented and reserve separate identities for evaluation.

The threshold tool tests cutoffs from 0.01 to 0.99. The balanced choice minimizes the sum of the false match and missed match rates, breaking ties toward the higher cutoff. **Use in settings** edits the form. Review the change and save it separately.

## From sightings to attendance

With the default rule, a single strong match can qualify. Two probable or otherwise supported sightings need distinct checkpoints. An empty later view doesn't cancel earlier evidence.

| Rule | Evidence required for Present |
| --- | --- |
| Standard | One strong match or two qualifying checkpoints |
| Paired | Two qualifying checkpoints at least 60 seconds apart |
| Separated | A strong match and another qualifying checkpoint at least 60 seconds apart |

A named candidate who falls short stays in **Review**. A student with no named candidate gets **Not detected**. The teacher resolves both cases. The system doesn't infer absence from a failed camera.

For timed rules, all cameras in a checkpoint must agree on elapsed time. A gap of 59.1 seconds stays below the threshold even if the wall clock crossed a minute boundary. The app keeps fractional elapsed seconds and compares integer nanoseconds. A missing timestamp leaves the observation available for review.

## What changes after enrollment

The app uses pretrained SCRFD and ArcFace models. Approving a new appearance adds a reference vector for that student. It leaves the network weights and the five enrollment photos unchanged.

A proposed update needs strong original-reference evidence from different checkpoints, adequate image quality and a gallery recheck. The teacher compares the current crop with the original. Approval keeps one entry per calendar day and the latest 20 entries. A second approval on the same day replaces the earlier entry.

An approved vector can support a separated candidate already in the review band. It can't choose a different student. **Compare** removes this support while leaving the other decisions in place. An ERP correction never trains the model.

## Optional checks

- **Mirror retry** uses the mirrored crop and a combined embedding. Both must support the original candidate. A successful retry can reach probable. It still needs a second checkpoint.
- **Covered-face retry** masks the lower 40% of an aligned crop and checks both orientations. Neither retry can rescue a face the detector missed.
- **Photo support** checks agreement across original references. It can withhold a match that relies too heavily on one enrollment image.
- **Presentation screening** runs on eligible live crops at least 80 pixels per side. A class-1 score of 0.85 or above flags the image for inspection. This warning alone doesn't decide attendance or prove a replay.
- **Expressions** run in a separate display. The system doesn't use facial expressions to infer attention, identity or attendance.

## What we trained

The locally trained component is a small regression network in `models/quality/stability.npz`. It uses nine features, including embedding norm, brightness, contrast, clipping and image detail. Two hidden ReLU layers have 16 and 8 units. The output estimates how similar a degraded embedding would be to its clean counterpart. It helps diagnose a camera view.

The [training record](models/quality/experiment.json) has 100 training views from one person and 100 held-out views from a second person. Mean absolute error was 0.1004, compared with 0.1648 for a constant training median. Two identities are too few to generalize to a classroom.

The same development study tried selective mirror retries. Across 200 transformed views of ten portraits, the original method supported 87 and selective retry supported 90. The study used aligned crops and no unenrolled visitors. The variants share source images, and we used the results to choose the strategy.

## Why we kept the stricter rules optional

The [offline experiment](https://github.com/Vinchuu/Class-Sense/blob/main/REGISTER_TESTS.md#recognition-experiments) replays the same synthetic rosters and probes under different rules. Each row below uses six checkpoints, 960 scripted present cases and 240 scripted absent cases across seeds 401–412.

| References | Rule | Correct present / 960 | False present / 240 | Present cases missed or pending |
| --- | --- | ---: | ---: | ---: |
| Originals | Standard | 625 | 10 | 335 |
| Adaptive | Standard | 918 | 12 | 42 |
| Adaptive | Paired | 918 | 12 | 42 |
| Adaptive | Separated | 371 | 5 | 589 |
| 20% of updates assigned to the wrong student | Standard | 856 | 12 | 104 |

Separated avoided seven false marks relative to Standard with adaptive references. It also left 547 additional present cases unresolved. A separate mixed-reference trial prevented 30 false marks at the cost of 13 extra unresolved cases. These are trade-offs in generated data. They don't justify choosing a classroom threshold.

## Storage boundary

A live checkpoint writes its camera views in one SQLite transaction. The protected draft includes labels, detections and JPEGs. On recovery the app checks every image, keeps the report photos in memory and transfers the remaining protected images into history. A changed draft blocks the save.

Finalizing the database entry also retires the draft. The Word, text and CSV files live outside SQLite. The app removes newly published files on a handled save error, but a power loss between file publication and database commit can still leave an orphaned report. Check lecture history before retrying.

For installation paths and retention, see [the operator guide](PROJECT_GUIDE.md#evidence-and-retention).
