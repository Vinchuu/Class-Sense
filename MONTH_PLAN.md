# ClassSense development plan

Om Bhamare · B.Tech final-year project

**Current stage — Day 12.** The image experiment compares Fast and Balanced on the same 28 transformed frames. Open **Face size** in the experiment window or see the [test procedure](REGISTER_TESTS.md#face-size-and-image-quality).

The demo runs on Windows with simulated camera inputs. The final decision stays with the teacher. There is no ERP integration or application login in this scope.

## Days 1–10

| Day | Work completed in software | How to check it |
| --- | --- | --- |
| 1 | Set up a practice register, lecture and disputed result. | `Practice Day 1.cmd` in the checkout |
| 2 | Added the two-camera rehearsal, hidden display and compact reports. | `Practice-Day-2.cmd --check` |
| 3 | Made drafts searchable and recoverable after an interrupted lecture. | `scripts/check_draft_review.py` |
| 4 | Kept accepted enrollment photos when another image fails. Added duplicate checks. | `scripts/check_register_gui.py` |
| 5 | Exercised imports of 90, 100, 150 and 200 students and repeated rolls across divisions. | `tests/test_register_lifecycle.py` |
| 6 | Added subject rosters and checks for missing or transferred students. | `tests/test_roster_selection.py` |
| 7 | Tested preview, manual capture, duplicate feeds and partial outages. | `tests/test_frame_history.py`, `tests/test_capture_schedule.py` |
| 8 | Linked the review roster to numbered faces and saved the last review position. | `scripts/check_saved_review.py` |
| 9 | Checked keyboard navigation, long labels and board layouts. | `scripts/check_keyboard.py`, `scripts/check_display.py` |
| 10 | Replayed two 100-student lecture workflows and checked evidence lookup across divisions. | `scripts/check_workflow.py` |

The Day 10 comparison used six scripted attempts per build. Median lecture startup moved from 427 to 452 ms. Finding the disputed image moved from 724.5 to 652 ms. Typing, human decisions and camera inference were outside the measurement. The original 30-second startup and 45-second lookup targets still need observed users.

## Day 11

The [test notes](https://github.com/Vinchuu/Class-Sense/blob/main/REGISTER_TESTS.md) contain the commands. The [recognition design](PROJECT_EXPLANATION.md) explains why the current experiments can't establish a classroom error rate.

| Issue | Change | Regression check |
| --- | --- | --- |
| A mislabeled or incomplete CSV could distort the score. | Compare the labeled copy with the untouched export. Reject duplicate keys, malformed counts and altered proposals. | `tests/test_evaluation_inputs.py` |
| Failed experiments could look complete. | Stage the run and check its files and settings before publishing. | Interrupt a write and verify that no trial directory is published. |
| Offline tests created classroom directories. | Start each benchmark and experiment with a new temporary gallery. | Run both tools in a fresh extracted installation and check for an unexpected data folder. |
| The recorded model could change during inference. | Compare file checksums before and after the run. | `tests/test_experiment_models.py` |
| A compact report could miss someone visible in the available views. | Keep the best overview and compare pairs for the other two slots. | `tests/test_compact_report.py` checks 100 constructed cases against exhaustive pair selection. |
| Draft recovery retained every JPEG. | Verify views individually and load only the selected photos into the report. | Check all saved views after a failed transfer and retry. |
| Two captures 59.1 seconds apart could meet the 60-second rule. | Keep fractional seconds and compare integer nanoseconds. Exclude conflicting camera times from timed confirmation. | `tests/test_schedule_coverage.py` |

### Two measurements worth keeping

- **Recovery memory.** With 200 synthetic students and 18 views over six checkpoints, median peak Python allocations went from 13.049 to 3.659 MiB. Median verified recovery took 1.082 and 1.135 seconds respectively. Three runs per path used the same 615,732-byte JPEG. The measurement excludes export and native allocations.
- **Timing boundary.** A seeded sweep compared 10,000 pairs with gaps from 59 to 61 seconds. The previous code confirmed 2,461 early. The corrected code confirmed none early and missed no qualifying pairs. The sweep concentrates on the cutoff and uses scripted identities.

## Day 12

The experiment uses the bundled sample photo. It scales the source around the face center on a fixed 512 × 512 canvas. Each width gets a clear view, a blurred view and two exposure changes. The run checks matching frame hashes before publishing a pair.

| Target width | Found out of 8 | Reached matching out of 8 |
| ---: | ---: | ---: |
| 8 px | 4 | 0 |
| 12 px | 5 | 1 |
| 16 px | 7 | 7 |
| 24 px | 8 | 8 |
| 40 px | 8 | 8 |
| 64 px | 8 | 8 |
| 88 px | 8 | 8 |

Each row is four transforms × two modes on one identity. Fast produced 19 usable views and Balanced produced 21. The added clear 12 px view went to review. The added blurred 16 px view remained unknown. Neither added an automatic present mark. The 12 px bright view went from missing to detected but failed quality checks.

This sample gives no basis for changing the classroom thresholds or estimating camera distance. No independent negatives were available for this comparison.

### Classroom framing

Preview and saved Coverage now use the same 12 regions. Lighting advice uses the brightness of a detected face rather than the whole frame. The size, detection and focus requirements for matching stay unchanged. Repeat the preview after adjusting the camera to compare detections and lighting. In a saved lecture, use Coverage to find when a problem started in a particular square. Run the [region checks](REGISTER_TESTS.md#regional-camera-checks) with simulated cameras.

Day 12 also covers report photo selection, shared camera matches, recognition speed and the reasons behind attendance proposals. See [Reading a saved lecture](PROJECT_GUIDE.md#reading-a-saved-lecture). Word imports now wait until export. Mirrored retries prepare one batch of crops at a time.

The teacher review now has a pending case list and a reversible brightness adjustment. Check the [extended lecture rehearsal](REGISTER_TESTS.md#extended-lecture-rehearsal) after changing draft handling. Research compares Fast and Balanced on the same saved image trials.

## Day 13 engineering checks

The three-hour accelerated rehearsal covers 200 students and 240 images. Check the working set at 30, 60, 90 and 120 checkpoints. Only eight temporary vectors per student should survive. Compare five-reference rankings against a full sort and verify stale draft selections fail before decryption.

For distant seats, repeat the framing check in Fast and Balanced at the same resolution. Keep detection counts separate from accepted matches. See [Distant seats and duplicate matches](PROJECT_GUIDE.md#distant-seats-and-duplicate-matches).

The five-photo form now separates mean image quality from identity agreement. The comparison page exports aggregate outcomes. [Repeat an evaluation](PROJECT_GUIDE.md#repeating-an-evaluation) with independent labels before reporting accuracy. Synthetic tests exercise the calculation and cannot supply a classroom accuracy figure.

## Days 13–20

The question for these experiments is how many actual students we leave unresolved for each false mark we prevent. Use the same probes for both sides of a comparison. Keep a record of rejected inputs.

| Day | Planned comparison | Result to keep |
| --- | --- | --- |
| 13 | Fill five reference slots with consistent and mixed samples. | Source count, rejected images and rejection reasons. |
| 14 | Separate calibration and evaluation by source identity. | Two manifests with no source or derivative overlap. If there are too few identities, document the gap. |
| 15 | Replay Fast and Balanced with original references only. | Precision, recall, false marks, unresolved counts, latency and peak memory. |
| 16 | Compare one checkpoint with six. Include late arrivals and outages. | A per-session discrepancy table and a definition of observed presence. |
| 17 | Toggle the mirror retry on identical inputs. | Added correct matches, added mistakes and processing cost. |
| 18 | Compare original references with approved updates from earlier dates. | Cases helped and harmed by adaptation, including incorrect updates. |
| 19 | Compare the stability predictor with a constant and simple image features. | Error on unseen identities if independent samples are available. |
| 20 | Freeze the thresholds and replay the reserved evaluation set once. | Versioned results, all failure cases and a decision on each optional check. |

If independent samples are unavailable, keep the output labeled as a simulation. Don't tune thresholds on the final evaluation set.

### Days 14–19 replay

Run [the paired experiments](PROJECT_GUIDE.md#running-the-paired-experiments) to generate the following files. Keep the Day 20 evaluation separate.

| Day | Output | Limitation |
| --- | --- | --- |
| 14 | calibration_sources.csv and evaluation_sources.csv | Separate synthetic identities only. All image transformations share one real source. |
| 15 | mode_scores.csv | Original-only gallery, one source and one artificial decoy. |
| 16 | evaluation_cases.csv | One or six scheduled points. Arrival at point four. Outages at points one and four. |
| 17 | image_pairs.csv | Mirror off and on see the same pixels. Additional matches may still need review. |
| 18 | evaluation_scores.csv | Prior and deliberately contaminated updates are simulated. |
| 19 | stability.csv | Constant, simple regression and installed model use the same 12 test distortions. Unseen-person error remains unmeasured. |

## Day 20 · Frozen confirmation trial

The [frozen settings](research/day20-v1.json) and replay code were committed at `c0a0c94` before opening the reserved set. The first calibration attempt required three adaptive-only sightings and exceeded the recall budget. The revised Guarded option accepts one unflagged Strong match with an extra 0.10 margin, or two unflagged matches one minute apart. On 24 calibration sessions it minimized false marks among the rules within 1.5 percentage points of Standard recall in both conditions.

[Evaluation report](research/day20-v1/report.html) · [Aggregate scores](research/day20-v1/scores.csv) · [Failures and pending cases](research/day20-v1/failures.csv) · [All simulated decisions](research/day20-v1/cases.csv)

The reserved replay used 60 sessions with 80 present students and 20 absent students per session. The same sessions were replayed with slots one and four removed. Twenty present students per session arrived at slot four. One similar visitor stayed for one, two or six slots. Each condition has 4,800 present and 1,200 absent cases. Do not pool conditions as independent samples.

| Condition | False marks, Standard → Guarded | Recall, Standard → Guarded | Additional present cases in Review |
| --- | --- | --- | --- |
| All six slots | 44 → 40 | 95.38% → 95.04% | 16, including 14 late arrivals |
| Two outages | 22 → 20 | 86.44% → 85.23% | 58, including 45 late arrivals |

All prevented false marks involved a visitor observed at only one checkpoint. Repeated visitors remain a limitation. No additional present cases became Not detected. Guarded met the recall budget, but F1 fell in both conditions. Keep Standard as the default and use Guarded only when staff can review the additional cases. Paired and Separated remain optional. Both exceeded the outage recall budget during calibration.

### Decisions on optional checks

| Check | Decision and evidence |
| --- | --- |
| Fast and Balanced | Keep Fast as the default. Test Balanced on distant seats. Extra detection passes cost time. |
| Mirror and masked retries | Keep opt-in. Day 17 found no added matches on the single source. Masked retries still need independent testing. |
| Adaptive references | Require teacher approval and permanent-photo agreement. Day 18 showed both improvements and new errors. |
| Photo consensus and semester conflict checks | Keep opt-in. This replay tests confirmation after matching and does not establish the effect of these checks. |
| Stability and expression models | Advisory only. The stability network did not outperform simple features on the single-source trial. |
| Presentation screening | Standard retains the warning. Guarded excludes flagged observations. The simulation included no presentation attacks, so this exclusion has regression tests only. |

The Git archive contains synthetic results only. The manifest records the exact lock and file hashes. Do not tune on the reserved outcomes. A new comparison needs fresh identities and a new version.

## Days 21–30

| Day | Planned work | Acceptance check |
| --- | --- | --- |
| 21 | Inject presentation warnings and unavailable model responses. | A warning reaches the teacher without deciding attendance. |
| 22 | Run a full hour without advancing the practice clock. | Record actual times, six expected slots and memory use. |
| 23 | Interrupt a save, disconnect one feed and reopen two drafts with the same subject. | Recover the correct lecture once. No duplicate history or mail. |
| 24 | Exercise offline export and mock SMTP failure. | Word and text reports survive. No technical CSV leaves the machine. |
| 25 | Repeat the load tests with 90–200 students and 1,000 reports. | Hardware details, cold and warm timings, peak memory and slowest operation. |
| 26 | Replay a full simulated class against an independently prepared register. | Account for every discrepancy, including students with no detections. |
| 27 | Fix the three failures with the highest impact. | A failing example and a passing regression test for each change. |
| 28 | Build and extract the Windows installer. | Empty initial register, local startup, cleanup rehearsal and recorded checksum. |
| 29 | Prepare the project report, architecture diagram and fallback recording. | Every reported number has a source, denominator and stated limitation. |
| 30 | Rehearse the five-minute demonstration and viva. | Freeze the commit, installer, test record and demonstration inputs. |

## Earlier notes

The [repository before the documentation rewrite](https://github.com/Vinchuu/Class-Sense/tree/8a8f0c04a84240f4662046de6eaf90667e2d95d8) retains the detailed daily log, old benchmark tables and original checklists. Use that snapshot when comparing historical behaviour. The current guides describe the current build.

### Day 20 follow-up experiments

The [visitor simulation](research/visitor-margin.json) uses 30 new seeds (51101–51130). With all visitors enrolled and reference weight 0.80, the Guarded margin reduced false marks from 30 to 5 while keeping 2,360 correct marks. At 0.92, both checks had zero false marks but six more present cases went to review. Unregistered visitors still produced 85 false marks. Keep the check optional.

The [stability comparison](research/stability-candidates.json) uses 40 variants of one portrait. Each fold holds out one distortion family for the fitted baselines. The installed network had the lowest average absolute error (0.1073), though four neighbors worked better on noise (0.0799 versus 0.1399). The network was already trained and this comparison has no independent identities. Keep its weights unchanged.

### Day 20 camera regression

The [two-camera comparison](research/attendance-regression.json) uses simulated vectors from seeds 62001–62020, six checkpoints per lecture, ten late arrivals and six repeated enrolled visitors. One camera produced 1,421 correct marks and 5 false marks. Two cameras produced 1,556 correct and 11 false. Checking for contradictory enrollments kept 1,556 correct and reduced false marks to 6. Of the remaining present students, 43 went to review and one was undetected.

This baseline exercises ranking, semester conflicts and attendance decisions. It does not exercise the image detector, enhancement model or live camera hardware. It is separate from the frozen Day 20 evaluation.

### Day 20 image conditions

Run **Run Camera Study.cmd** to reproduce the [condition counts](research/condition-study.json) and attendance comparison. On the bundled image, Fast and Balanced each matched 26 of 42 probes. The two smallest widths had no matches. At 40, 64 and 88 pixels both modes matched all six variants. This is a sensitivity check on one source, not a minimum face width recommendation.

The continuity and region warnings are for private review. Neither affects the decision thresholds. The adaptive drift filter needs longitudinal validation, and the optional coverage retry still needs physical camera testing.

### Day 20 dense classroom detector

In the [two-thread Light run](research/dense-light.json), fixed zones found no usable targets at 16 pixels. Automatic Balanced recovered 12 of 100 in a single extra scan. Median processing rose from 1,283 to 1,652 ms. Both methods covered 100 of 100 targets at 24 and 40 pixels. These are repeated copies of the same portrait on a 1080p canvas. The benchmark excludes embedding and identity matching.

## Day 21 · Presentation screening and faculty evidence

Injected invalid model output during a two-face check. The first warning survived, the second face remained unscored and the next eligible check succeeded after the cooldown. Tests also cover unavailable views and both report formats. These cases exercise error handling. They do not measure physical attack detection.

The [four-frame experiment](research/reconstruction.json) uses a single source with simulated sampling offsets. At a crop width of 16 pixels, similarity rose from 0.4361 for the best individual sample to 0.5951 after reconstruction. Keep this offline until real motion, registration errors and impostor trials are available.

### Day 21 follow-up

The [presentation study](research/presentation_study.json) rejected an exact replay through frame history. The passive model did not flag any simulated print, glare or blur variant. These probes cannot measure physical attack detection.

In the [registration stress test](research/motion_study.json), four-frame reconstruction beat the best individual frame at 16 pixels in five of five noise-only runs and zero of five runs with 0.25 px residual translation and slight rotation. Keep reconstruction offline. The five seeds represent perturbations of one image.
