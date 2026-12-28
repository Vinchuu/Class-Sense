# ClassSense · 30 days to a software demonstration

**B.Tech project · Om Bhamare**  
The first ten days cover the classroom workflow, the next ten cover recognition experiments, and the final ten cover reliability and presentation. Use scripted inputs, synthetic registers and permitted sample photographs. No classroom or volunteer session is required.

## What we want to demonstrate

A teacher on a Windows smartboard can select a lecture roster, check camera placement, start a 60-minute session, recover from a failure and resolve a disputed result using photographs. The teacher records final attendance in the college ERP. ClassSense proposes observations. There is no sign-in or direct ERP write in this scope.

The research question is whether repeated observations, additional camera zones, selective mirror retries and teacher-approved adaptations recover missed students without increasing false presence marks. Expressions stay optional and independent of this study.

**Working rule** — End each session with a tested change or a recorded result. Save the build ID, input conditions, failure cases and next question. Start the following session by reproducing the most important unresolved issue. A useful day can end with rejecting a model change. Avoid spending a session on decorative features while a core teacher task fails.

## Work queue and completion criteria

Use the numbered days below as a schedule. Work through these tasks in priority order when access to people or equipment changes. Check a task off only when its evidence is available.

### 1. Student identity and register integrity

- [x] Use Roll, Name and Division for manual entry, Excel and CSV. Treat a division and roll pair as unique. Preserve text rolls and simple Excel zero padding. Test 90, 100, 150 and 200 records with a second import and restart.
- [x] Test existing photos, updates, saved rosters, history, camera evidence and interrupted lectures against an upgraded synthetic database. Reject collisions without merging. Check that a reused roll gets a fresh internal key.
- [x] Give teachers a blank Excel template, a division filter and a preview of the selected divisions. Warn about roster entries that no longer exist.
- [ ] Resolve year and semester turnover. For now use distinct division names such as SE-A and TE-A. Test a student moving to a new section, a withdrawn student and a repeated roll in a new academic year. Add an archive and a deliberate transfer workflow before supporting automatic promotion. Historical reports must retain their original names and divisions.
- [ ] Rehearse the upgrade on a synthetic legacy register. Compare totals and inspect one reference and one old report per division. Never overwrite approved historical exports.

### 2. Teacher workflow and failure handling

- [x] Script two subject and division workflows. Count actions and time page transitions separately from simulated input delays.
- [ ] Check simulated scaling with long names, two divisions and disconnected cameras. Record clipped controls.
- [ ] Disconnect a camera during a checkpoint, reconnect and end during processing. Compare expected versus saved checkpoints. Missing images must be distinguishable from an empty room. Recover two interrupted lectures with the same subject and verify their times.
- [ ] Time a disputed case from search to the correct numbered image. Check missing and expired evidence, email failure, manual resend and the final ERP handoff. Confirm that the teacher can finish without network access. Record the exact files sent in a controlled test.
- [ ] Measure recovery latency for 200 students on the target board. Log at least five cold and five warm runs, the slowest stage and the longest visible delay. Investigate the earlier intermittent packaging test timeout.

### 3. Recognition and research contribution

- [x] Document fixture sources, storage and deletion. Verify local evidence expires. Keep exported copies separate.
- [ ] Define expected attendance in fixture manifests before running the simulation. Keep test inputs separate from calibration.
- [ ] Compare one capture with six checkpoints, then Fast with Balanced using the same images. Compare five references alone against teacher-approved updates. Evaluate mirror retry separately. Keep all other settings fixed for each comparison.
- [ ] Include unknown people, same-roll students in another division, side views, glare, masks and partial occlusion. Record false presence, missed presence and unresolved cases by seat zone. Include the count behind every percentage.
- [ ] Test replay warning handling with synthetic scores. Keep expressions independent of attendance.
- [ ] Report checkpoint time, memory and camera failures alongside accuracy. Select a default only after comparing errors and review time. If a change increases false presence, retain the safer configuration and document the trade-off.

### 4. Deployment and final-year submission

- [ ] Run a complete 60-minute lecture on the intended Windows machine. Repeat with the network disabled. Check all six scheduled observations, a manual capture, saved documents, reconnect and restart.
- [ ] Install on a second Windows machine, test a clean first run, an upgrade and a rollback with temporary data. Confirm the installer includes no student records or teacher credentials.
- [ ] Prepare a reproducible evaluation table, system diagram, limitations, dependency and model credits, teacher guide and five-minute demo. Show a correct match, an unresolved case, correction evidence and a recovered lecture. Distinguish pretrained networks, the project's decision logic and any separately trained model.

### Test log to copy for each session

| Build and device | Task and input size | Expected result | Observed result and time | Evidence file | Follow-up |
|---|---|---|---|---|---|
| | | | | | |

## Day 1 progress

The register now previews all import rows and distinguishes new, existing and invalid entries before writing. A change between review and import causes the transaction to roll back if a previously existing student disappears or a new one appears. Imported student fields are locked during photo collection. Switching away with unsaved photos asks for confirmation.

On the development computer, use [Practice Day 1.cmd](<Practice Day 1.cmd>) and the [observer sheet](TEACHER_TRIAL.md). The simulated teacher workflow was checked automatically. The automated script does not measure teacher usability.

### Day 1 extension

Navigation now keeps the current screen in place during the next layout, reuses unchanged pages and loads settings sections as needed. The rounded sidebar uses forest green, amber and ivory. Check contrast, first-open latency and repeat navigation using the simulated navigation workflow.

Lecture setup now includes roster review with hidden selection counts, pending registration counts and reset. Framing checks show per-camera quality, resolution, offline cameras and zone use. The display reuses camera tiles and releases old source frames.

Directory filtering reuses existing rows. Selected pending students can be enrolled in display order. Camera capture skips already processed frames. Register backups can be checked before a restore. Offline recovery also lists semesters with missing databases when local snapshots remain.

Full screen enlarges navigation and table rows. Enrollment includes a pending queue, cached thumbnails and shorter pauses after successful guided shots. Light mode limits CPU inference and preview frequency. The directory supports touch selection, multi-word search and column sorting.

Enrollment now provides cropped previews and an optional side-by-side comparison for rejected duplicates. Register tools show saved photo quality by division. Multi-selection supports transfers in one transaction. The separate Windows recovery launcher can restore a local backup when a damaged database prevents startup.

Profile editing, division transfers, seven-day recovery, local register backups, duplicate screening, quality guidance, named semesters and diagnostics are implemented. The current workflow is described in [Managing student records](PROJECT_GUIDE.md#day-1--managing-student-records). Synthetic tests cover roll collisions, expired recovery, cross-semester isolation, damaged backups, repeated face matches and diagnostic counts. Real classroom evaluation and the uncoached trial remain deferred. Day 2 is underway.

## Day 2 · Board readiness

The first-load work now prepares Live capture and Enrollment in small steps while Lectures is visible. The expression panel opens on demand. The checkpoint schedule uses a single timeline.

[Practice-Day-2.cmd](Practice-Day-2.cmd) runs the two-camera simulation. A stepped hour tests a frozen camera, total loss, partial loss and recovery. The automated scenario checks five of six scheduled checkpoints, eight saved views and private evidence review. Day 2 uses a camera-free display preview with six states and two aspect ratios. Automated checks measure clock text bounds and spacing. The optional Board check is outside the software evaluation. Glare, touch response and distance readability are unmeasured.

## Days 1–10 · Teacher experience

| Day | Work | Evidence of completion |
|---|---|---|
| 1 | Review the new register, enrollment, live view and reports with a teacher. Ask them to begin a lecture without coaching. | Time, hesitation points and a ranked list of three problems. Use temporary rosters. |
| 2 | Simulate the lecture display and test hidden startup. | Six clock states, two aspect ratios, 35 layout checks and a two-camera rehearsal. |
| 3 | Simplify the register and add searchable draft recovery. | Automated checks cover repeated subjects, empty and busy states, a damaged draft, retry and double submission. See REGISTER_TESTS.md. |
| 4 | Test enrollment with leading-zero rolls, repeated rolls across divisions and a mixed batch of good and bad photos. | A rejected photo has a specific explanation. Good photos survive. The teacher replaces one without starting over. |
| 5 | Test importing 90, 100, 150 and 200 synthetic students. Improve search, division selection and pending registrations. | Correct totals and division / roll pairs after import, duplicate handling and restart. |
| 6 | Test roster selection across two divisions. Add a clear current-roster summary if teachers miss the saved selection. | Teacher can switch sections without carrying unintended students into the next session. |
| 7 | Rehearse preview, camera disconnect, manual capture, hide view and end lecture. Review the wording of each state. | No attendance in preview. Hidden capture continues. No names on the board before deliberate review. |
| 8 | Run a disputed-attendance task. Find a student by roll, locate the right checkpoint and verify the numbered face. | Record time to evidence, number of clicks and what happens if the original image expired. |
| 9 | Check keyboard navigation, focus visibility, long subject names and touch controls at 100%, 125% and 150% Windows scaling. | No essential controls clipped. Primary touch actions aim for at least 44 logical pixels. Record actual devices tested. |
| 10 | Repeat the day 1 tasks with at least two reviewers where available. Fix the highest-impact issues and freeze the main layout. | Before/after timings and screenshots. Aim for under 30 seconds to start with a saved roster and under 45 seconds to find evidence. |

## Days 11–20 · Model and evaluation

| Day | Work | Evidence of completion |
|---|---|---|
| 11 | Define fixture sources and retention. | Dataset manifest and deletion checklist. |
| 12 | Simulate front, middle and back rows by changing image scale, blur and brightness. | Record pixel widths and transforms. Avoid claims about seating distance. |
| 13 | Exercise five reference slots per synthetic record. | Quality rejection log and distinct source counts. |
| 14 | Separate calibration and evaluation by original source. | Locked manifests with known expected outcomes and no overlapping derivatives. |
| 15 | Establish the original-reference baseline. Replay exactly the same views in Fast and Balanced modes. | Precision, recall, false presence count, unresolved rate, run time and peak memory for each mode. |
| 16 | Compare one capture with repeated checkpoints. Include late arrivals and partial outages. | A table of differences by session. Keep the definition of observed presence explicit. |
| 17 | Evaluate the selective mirrored retry with fixed roster, thresholds and images. Record added matches and added mistakes separately. | Paired observations with the retry off and on. Retain opt-in status if results are inconclusive. |
| 18 | Test approved appearance updates using prior dates only. Include eyewear and natural appearance changes where available. | Originals-only versus adaptive outcomes against independent labels. Audit incorrect and ambiguous matches individually. |
| 19 | Evaluate the stability predictor on new identities. Compare its error with a constant baseline and simple image-quality measures. | Held-out error and examples where its advice was misleading. Keep it advisory. |
| 20 | Freeze thresholds on calibration data. Run the locked test once and record every failure, including visitors and low-resolution seats. | Versioned results with denominators and a decision for each optional model. Never lower the cutoff merely to improve recall. |

## Days 21–30 · Reliability, simulated sessions and presentation

| Day | Work | Evidence of completion |
|---|---|---|
| 21 | Inject warning scores and unavailable results. | Verify review flags and failure handling. Replay detection accuracy stays unverified. |
| 22 | Run a full 60-minute rehearsal with 10-minute spacing and no manual captures. | Six scheduled checkpoints at minutes 0, 10, 20, 30, 40 and 50 when cameras stay available. Record actual times and memory. |
| 23 | Disconnect one stream, interrupt the test app between saves and simulate report-write failure in a disposable test installation. | Recovery uses only committed evidence, reports missing views and avoids duplicate history and mail. |
| 24 | Test offline startup, slow network, disabled mail and failed delivery using a mock mail server. | DOCX and TXT remain available, raw similarity CSV stays local, no external messages sent. |
| 25 | Load 90–200 synthetic students and 1,000 report files. | Timing, memory and hardware specifications. |
| 26 | Replay a full simulated class with an independent expected register. | Discrepancy log and anonymized metrics. |
| 27 | Resolve the three most important simulation failures. Repeat the relevant cases and check prior tests. | Reproduction and regression evidence for each fix. No new untested features. |
| 28 | Build the offline installer. Extract to an isolated temporary directory. Check the 15-day purge with temporary records. | Clean launch without development Python, empty initial data, correct retention, checksum and rollback notes. |
| 29 | Prepare the B.Tech report, architecture diagram, experiment tables and a short recorded fallback demonstration using approved examples. | Explain what is pretrained, what was trained locally, and how error rates were measured. Remove private data from slides. |
| 30 | Rehearse the viva and final demonstration. Freeze the final build and document the remaining limits. | Installer, source snapshot, test report, anonymized results, teacher quick start and a rehearsed five-minute demonstration. |

## Evaluation sheet

Use one line per session and configuration. Record the hardware, resolution, number of working cameras, roster size, independent roll call, mode, thresholds, retry state and adaptation cutoff. Count the same student once per lecture for attendance. Report camera-level detections separately.

| Measure | Calculation |
|---|---|
| Presence precision | Correct Present proposals divided by all Present proposals |
| Presence recall | Correct Present proposals divided by all independently present students |
| False presence | Independently absent students proposed Present, with count and absent denominator |
| Unresolved rate | Review plus Not detected divided by roster size |
| Review workload | Time for a teacher to resolve discrepancies, including finding the image |
| Model cost | Median and 95th percentile time per checkpoint, number of views and peak memory |

Use N/A when a denominator is zero. Compare identical subjects and sessions in pairs. Do not count augmented images as independent people. Report distinct source identities and simulated sessions. If a feature adds false presence marks, investigate before enabling it. Classroom accuracy remains unverified.

## Current starting point

The development build includes a revised Windows shell, direct lecture access, camera preview, hidden capture, enrollment photo slots and undo, and sectioned settings. The previous recognition study used ten photos of two people. Its 200 transformed views are only a development experiment. The dates and performance goals above are planning assumptions.

### Day 4 · Decision and image experiments

The offline runner compares paired checkpoint and gallery conditions, then applies four image transformations to one bundled source. In the five seeded simulations, the repeated lookalike increased false marks from 2 to 5 per 100 scripted absent sessions between one and six checkpoints. Both six-checkpoint configurations produced five false marks. Preserve the existing default policy pending independent evaluation. The next experiment should vary the lookalike frequency and the quality of approved references separately.

### Day 4 · Expanded paired run

Twelve seeded trials (401–412) give 1,200 scripted sessions per condition. Across six checkpoints with adaptive references, the standard rule made 12 false marks and missed or deferred 42 present cases. The time-separated rule reduced false marks to 5 and missed or deferred 589. Swapping 20% of recent samples produced 12 false marks and 104 missed or deferred cases under the standard rule. Keep the stricter rule optional. The masked retry did not recover the high-cover sample. Further evaluation needs independent images and identity labels.

### Day 4 · Paired validation

On new synthetic seeds 901–924, Paired prevented all three false marks for a one-time visitor and deferred one additional present case compared with Standard. When the visitor appeared twice or six times, both rules returned 15 or 24 false marks respectively. Paired remained optional. The next study needs independent visitor identities and different seating and visibility conditions.

### Day 4 · Distinct lookalikes

The initial 20 development rosters (1401–1420) compared three outside-score cutoffs. Requiring an outside score at least equal to the roster score and above or equal to the match threshold gave the best trade-off. On 40 new seeded rosters (1801–1840), false proposals were 116 with roster-only matching, 116 without visitor enrollment, 61 with half enrolled and zero with all enrolled. Each condition left 59 scripted present sessions pending or undetected. This measures a specific synthetic scenario. Do not enable outside-roster comparisons by default.

### Day 4 · Permanent photo support

Added an opt-in consistency rule, enrollment audit and safeguards for appearance updates. A synthetic outlier case went from Present to Review while the genuine match stayed Present. Keep the rule experimental until broader paired tests quantify missed confirmations. In six alternating local runs per version, the median semester comparison for 200 probes and 5,000 outside profiles fell from 335 ms to 206 ms. Both versions found the same 67 planted conflicts. This excludes model inference.

### Days 5–7 · Software rehearsal

**Day 5.** Imported 90, 100, 150 and 200 synthetic rows in each of CSV and XLSX. Reopening and repeating each import preserved the exact rolls, names and divisions. Tested exact roll search with leading zeros and a repeated roll.

**Day 6.** Tested moving a student to B, replacing a mixed roster with only B and opening the saved lecture. Only the selected student appeared in the lecture roster and label map. The board shows saved counts by division.

**Day 7.** The simulated two-camera run covers preview without attendance, hidden startup, partial and total outages, skipped manual capture, restored coverage, repeated frames and ending while inference is running. No physical camera or teacher session was used.

**Follow-up experiment.** On seeds 2101–2140 the revised optional rule left the consistent group unchanged at 115 false marks and 3,140 true confirmations. In deliberately mixed profiles it reduced false marks from 151 to 121 and true confirmations from 3,140 to 3,127. Each group had 3,200 scripted present and 800 absent cases. Leave the rule off by default. The next scheduled task is the Day 8 dispute rehearsal.

### Day 8 · Disputed attendance

Rehearsed a 200-student saved lecture with 12 camera views at six checkpoints. From a focused search box, the original path used two clicks after searching (select row, view evidence) and took 311 ms in one run. With =198 @A and Enter it took zero mouse clicks and 233, 152 and 172 ms across three runs. Timings cover automated query entry through photo load, excluding human typing, reading and verification. These local measurements do not establish a general speedup.

Verified checkpoint 3, camera 2, face 199, the highlighted bounds and the other camera. Two students with roll 001 required disambiguation in current results. A simulated expired lecture showed guidance without opening a photo or changing saved proposals. No physical testing was used. Day 9 covers keyboard and display scaling.

### Days 5–8 · Optimization pass

- Day 5. Search across preview pages, including exact division and roll. Test a 205-row file, a filter with no matches and a filtered import of all new students.
- Day 6. Show additions and removals before saving a lecture roster. Treat unavailable students separately.
- Day 7. Show which camera is offline and clear stale waiting messages after video returns. Rehearse with a two-camera simulation.
- Day 8. Keep result rows linked to the original student while filtering. On this machine six filter changes for 200 students took a median 8.01 ms before and 4.14 ms after, over 20 runs each. The benchmark in scripts/check_result_review.py measures filter code only and excludes display repaint and photo loading.

A direct GUI rehearsal timed out while recovering a draft. The worker traceback showed Tk font cleanup during Word generation. Both export paths now collect unreachable UI objects on the main thread before submitting the job. Two consecutive direct rehearsals passed after the change. Keep the direct launch in regression testing because a different runner masked the original failure.

### Day 8 · Large galleries and review navigation

Compared the previous matcher with the updated matcher on seeded synthetic vectors (seed 750, 512 dimensions, five references each). Ten alternating runs per version on one BLAS thread gave the following medians.

| Task | Earlier | Updated | Earlier / updated peak temporary allocations |
|---|---:|---:|---:|
| Five enrollment probes, 5,200 profiles | 37.75 ms | 39.17 ms | 51.82 / 2.74 MiB |
| 200 probes, 200-student roster | 5.17 ms | 5.09 ms | 3.42 / 3.11 MiB |
| 200 probes, 5,000 outside profiles | 143.47 ms | 130.36 ms | 4.93 / 4.12 MiB |

These measurements exclude inference. Enrollment traded about 1.4 ms for lower peak memory. A prototype that split classroom matrices produced small floating-point differences and was dropped. The retained version matched the benchmark rankings, scores and conflict positions. No recognition thresholds changed. The GUI rehearsal covers weak support filtering, switching between two unresolved students with the same roll and clearing the previous photo.

### Day 8 · ArcFace batches and repeated camera sources

For 12 aligned crops made by shifting a bundled sample, the median recognition-only time over three local runs with eight inference threads was 918 ms at batch four, 860 ms at six and 842 ms at twelve. A separate memory check showed working sets of 447, 467 and 548 MiB respectively. Chose six for this CPU tier. All three outputs were identical on the fixture. The trial does not establish performance on other hardware or accuracy on a classroom.

A two-camera rehearsal reproduced a copied image under a different camera number. The live worker now checks exact frame fingerprints across sources and skips redundant model work. The practice exercise checks duplicate feeds at one checkpoint and the model rehearsal checks a delayed copy. Recompressed frames or timestamps overlaid on video can still defeat this check. Recognition thresholds and attendance rules are unchanged.

The installer rehearsal also reproduced a saved-place timeout. The traceback showed Tk font cleanup on the photo worker during document parsing. The timeline now collects unreachable widgets on the UI thread before starting its worker. Keep the close, reopen and resume sequence in the packaged GUI rehearsal.

### Day 8 · Low scene change warnings

The bundled image trial in scripts/benchmark.py flagged a clock overlay, JPEG quality 60 and mild synthetic sensor noise. A one-pixel horizontal shift and a 24 × 24 changed region did not trigger warnings. The noise case shows why this check stays advisory. The test uses image transformations and supplies no classroom accuracy estimate. The 1080p scene comparison alone took a local median of 2.53 ms over 20 runs.

Check up to eight recent samples from the same camera, newest first. Ignore views with grayscale standard deviation below 12. The current heuristic requires a mean absolute difference at most 0.85 and maximum difference at most 8 across the reduced images. Camera health links to the paired checkpoints. Tests cover compact reports, camera isolation, expired evidence and returning to the selected student's original view.

### Day 9 · Keyboard and display checks

Ran scripts/check_keyboard.py with arguments 1, 1.25 and 1.5 on a Windows desktop at a forced 990 × 590 logical window size. Checked sidebar navigation, forward and reverse Tab, search focus, two long titles differing only by division, cancellation and focus restoration. Checked primary live and mock preview controls for 44 logical pixels of height with rounding tolerance. These are simulated app scales on one desktop. Physical touch, glare and readability from classroom seats remain untested.

The current lecture review rehearsal in scripts/check_result_review.py uses 200 synthetic students, duplicate roll numbers across divisions, 4K images and an unreadable file. At 650 × 500 logical pixels and simulated scales 1, 1.25 and 1.5, it checks keyboard filtering, returning to the chosen row, navigating unresolved cases, preserving zoom at photo boundaries and keeping the privacy cover closed during shortcuts.

Saved lecture review also passed scripts/check_saved_review.py at simulated scales 1, 1.25 and 1.5 with 200 students and 12 camera views. Checks include preserving a narrow search when the next case falls outside it, following the current student in an unfiltered roster, synchronizing keyboard focus after camera changes and releasing the photo when leaving the timeline. The timeline reuses indexed face positions to display decisions and face numbers.

Tested roster editing in a 570 × 450 logical window with 200 simulated students sharing roll numbers across two divisions. Covered filtered edits, keyboard traversal after removing the last selected row, undo and redo, and closing without saving at all three scales. The register tools rehearsal checks cancellation and confirmation before removing hidden selections.

Extended the directory rehearsal to 200 simulated records at 100%, 125% and 150% app scaling. Checked keyboard multi-selection, profile cancellation, duplicate rolls and a search change immediately before a transfer. Registry tests cover stale selections and destination conflicts. The transfer preview reads the register and the existing transaction rechecks changes at write time.

Import review now checks CSV and Excel student data again before saving. Rehearsed a 205-row file at 680 × 465 logical pixels and simulated app scales 1, 1.25 and 1.5. Checked status filters, keyboard paging, last-page confirmation, cancellation, stale preview recovery and skipping existing registrations. The preview remains a whole-file import.

Enrollment checks exercise repeated rolls in different divisions, empty and ambiguous searches, restricted queues and switching profiles during a delayed photo check. Tested primary control heights at a 990 × 590 logical window with simulated scales 1, 1.25 and 1.5. The register tools rehearsal saves five synthetic samples and checks the queue pauses after exhausting an exact-roll search.

Reports rehearsal in scripts/check_reports.py uses 1,003 temporary exports, similar long titles and several file formats. Tested at 990 × 590 logical pixels with simulated app scales 1, 1.25 and 1.5. Checked keyboard search, date and type combinations, retained filters after refresh, cancellation, changed files and bulk deletion scope. Opening files is mocked. Deletion exercises only the temporary folder.

Retention rehearsal uses scripts/check_retention.py at 740 × 560 logical pixels with simulated app scales 1, 1.25 and 1.5. Tested database-only expiry, cancellation and a changed preview. Unit tests use temporary folders to check fixed cutoffs, file changes, locked file retries and preservation of recent evidence and historical attendance.

Settings rehearsal at 990 × 590 logical pixels with simulated app scales 1, 1.25 and 1.5 covers long subject titles, invalid recipients below the visible area, unfinished subject entries, keyboard shortcuts and successful saves. The navigation rehearsal covers save, discard and cancel, including cancellation of an app close and keeping a stream address out of the confirmation.

### Day 10 · Classroom workflow baseline

Freeze the primary navigation, live controls, review layout and supported minimum window for the model evaluation phase. Keep fixing reproducible defects. No teacher, physical smartboard or real student participated.

Compared commit `cf96196` with the Day 10 layout on one Windows desktop at 125% scaling. The same script alternated Database Systems A and Computer Networks B three times each. Both saved rosters contained 100 synthetic students with the same rolls. The first run includes initial page setup. All 12 scripted runs selected the intended roster and verified the student ID, face number and highlight in the saved photo.

| Task | Day 9 runs in ms | Day 10 runs in ms | Median change |
|---|---|---|---|
| Start through first checkpoint | 519, 427, 453, 427, 411, 426 | 558, 422, 466, 501, 438, 401 | 427 to 452 ms |
| Find evidence from Lectures | 657, 749, 727, 710, 722, 752 | 706, 656, 781, 648, 591, 612 | 724.5 to 652 ms |

Starting took six scripted actions. Open a new lecture, open the chooser, enter the subject and division, confirm, preview and start. Finding evidence took four actions after focusing the lecture search. Enter a reference, click the matching card or press Enter, enter the roll and division in the roster and press Enter. The harness focuses the roster field directly. The stop and export between tasks is outside both timings. Simulated detections and generated frames replace camera and inference delays. Text entry is instantaneous. There are no simulated thinking delays. Results vary across runs and do not establish human performance against the 30 and 45 second targets.

Most important fixes were rejecting stale lecture and draft selections, distinguishing single-letter divisions and centering a unique face candidate with surrounding context. A single-camera preview leaves the top row unobstructed. The active subject stays readable. No change to recognition or attendance rules.

Run `python scripts/check_workflow.py --output previews/day10-repeat` with a new directory name for window screenshots and timings. The original local comparisons are in `previews/day10-final-before` and `previews/day10-final-after`. Screenshots stay out of version control.

## Day 11 · Offline evaluation inputs

The experiment manifest in `src/core/experiment_manifest.py` defines the source checksum, synthetic
labels, seed groups and expected comparisons before inference. Each successful run includes a
`conditions.json` snapshot. See the deletion checklist in PROJECT_GUIDE.md.

Checked 680 synthetic comparison rows across four experiment groups and 33 image measurements
from one source. The counts include paired comparisons of the same rosters. On the blurred sample,
all three modes detected a face but produced zero usable embeddings. Keep this case in the next
scale and blur study. No matching thresholds changed. Isolated retention testing covered preview,
cancellation, a changed selection and confirmed removal of expired items.

### Day 11 follow-up · Review coverage and interrupted experiments

An optional comparison with the untouched lecture export checks coverage and original predictions
before scoring. Observation counts must be non-negative integers. Experiment runs publish only after
all ten outputs and the checksum manifest are written. Tests cover interrupted writes, missing files,
edited results, reordered reviews and incomplete or substituted rows. See PROJECT_GUIDE.md for commands.

### Day 11 follow-up · Storage isolation and result checks

The experiment and CPU benchmark now use fresh temporary galleries without changing classroom
paths. Both check the same bundled image before inference. The verifier checks the saved settings,
rejects duplicate JSON fields and flags unexpected files before publication or later review.
Older runs with only result checksums still support output verification with a settings warning.

### Day 11 follow-up · Reproducing the model setup

Record model file checksums before loading and compare them again before publishing. Optional
model verification compares the local installation against a saved run. Tests cover missing,
empty, unreadable model formats, replacements of equal size and changes to optional stability
weights. Record Python, ONNX Runtime, thread count and Light mode for timing comparisons.

### Day 11 revisit · Compact reports and draft recovery from Days 2–3

Kept the first overview and checked complementary pairs for the remaining two DOCX slots.
A constructed 12-student example now covers 12 instead of 11 in three photos with the same
attendance decisions. Recovery checks expiry again before saving and compares protected draft
contents to catch changes even when the count of views stays the same.

On a synthetic 200-student draft with 18 camera views across six checkpoints, verified recovery
using the original in-memory path versus the dashboard path took median 1.082 and 1.135 seconds
respectively over three alternating runs per path. Traced Python peak allocations fell from
13.049 to 3.659 MiB. Each view used the same 615,732-byte 720p test JPEG. These measurements
cover recovery with image validation only, excluding export, process memory and real cameras.

### Day 11 revisit · Multi-camera timing and report coverage

Preserved fractional elapsed seconds and checked all views in a checkpoint before using the time
for Paired or Separated. Tested all 1,000 millisecond starting offsets at exactly 60 seconds
and one microsecond below it. Added a seeded 10,000-case two-camera sweep over 59–61 second gaps
and checks for reversed camera order, missing schedule fields, invalid times and draft recovery.
These synthetic cases test timing decisions with scripted matches. They do not measure recognition accuracy.
