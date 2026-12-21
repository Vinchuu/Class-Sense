# ClassSense · 30 days to a classroom pilot

**B.Tech project · Om Bhamare**  
Start on the first available working day. Count 30 project days. The plan reserves the first ten for teacher experience, the next ten for evidence and recognition, and the last ten for classroom trials, corrections and the demonstration. Days can move around room availability.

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
- [ ] Rehearse the upgrade on a copy of an actual college register on its original Windows account. Compare totals and inspect one reference and one old report per division. Never overwrite approved historical exports.

### 2. Teacher workflow and failure handling

- [ ] Observe two teachers separately. Give each a subject and division, then time opening the right roster, checking the camera and starting a lecture. Record wrong taps and requests for help. Repeat with a different subject after improvements.
- [ ] Check touch targets, glare and readability at the desk and back row. Try 100%, 125% and 150% Windows scaling. Repeat with long names, a long subject, two divisions and a disconnected camera. Save screenshots using invented names.
- [ ] Disconnect a camera during a checkpoint, reconnect and end during processing. Compare expected versus saved checkpoints. Missing images must be distinguishable from an empty room. Recover two interrupted lectures with the same subject and verify their times.
- [ ] Time a disputed case from search to the correct numbered image. Check missing and expired evidence, email failure, manual resend and the final ERP handoff. Confirm that the teacher can finish without network access. Record the exact files sent in a controlled test.
- [ ] Measure recovery latency for 200 students on the target board. Log at least five cold and five warm runs, the slowest stage and the longest visible delay. Investigate the earlier intermittent packaging test timeout.

### 3. Recognition and research contribution

- [ ] Before collecting images, agree participation, an alternative attendance route, access to the board, storage and deletion with faculty. Keep real names and photographs out of public slides. Verify removal of corresponding local evidence after the retention period. Track exported and emailed copies separately.
- [ ] Collect independent manual attendance for each approved session. Separate enrollment, calibration and final test days. Freeze thresholds before scoring. Keep test images out of adaptation until the session is scored.
- [ ] Compare one capture with six checkpoints, then Fast with Balanced using the same images. Compare five references alone against teacher-approved updates. Evaluate mirror retry separately. Keep all other settings fixed for each comparison.
- [ ] Include unknown people, same-roll students in another division, side views, glare, masks and partial occlusion. Record false presence, missed presence and unresolved cases by seat zone. Include the count behind every percentage.
- [ ] Test print and screen replay flags with volunteers. Record real faces flagged and replays missed. Keep flagged cases for review. Keep expressions optional and separate from attendance or grading.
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

On the development computer, use [Practice Day 1.cmd](<Practice Day 1.cmd>) and the [observer sheet](TEACHER_TRIAL.md). The simulated teacher workflow was checked automatically. The uncoached teacher trial, task timings and ranking of observed problems are pending. The automated script does not measure teacher usability.

### Day 1 extension

Navigation now keeps the current screen in place during the next layout, reuses unchanged pages and loads settings sections as needed. The rounded sidebar uses forest green, amber and ivory. Check contrast, first-open latency and repeat navigation on a physical smartboard during the future trial.

Lecture setup now includes roster review with hidden selection counts, pending registration counts and reset. Framing checks show per-camera quality, resolution, offline cameras and zone use. The display reuses camera tiles and releases old source frames.

Directory filtering reuses existing rows. Selected pending students can be enrolled in display order. Camera capture skips already processed frames. Register backups can be checked before a restore. Offline recovery also lists semesters with missing databases when local snapshots remain.

Full screen enlarges navigation and table rows. Enrollment includes a pending queue, cached thumbnails and shorter pauses after successful guided shots. Light mode limits CPU inference and preview frequency. The directory supports touch selection, multi-word search and column sorting.

Enrollment now provides cropped previews and an optional side-by-side comparison for rejected duplicates. Register tools show saved photo quality by division. Multi-selection supports transfers in one transaction. The separate Windows recovery launcher can restore a local backup when a damaged database prevents startup.

Profile editing, division transfers, seven-day recovery, local register backups, duplicate screening, quality guidance, named semesters and diagnostics are implemented. The current workflow is described in [Managing student records](README.md#day-1--managing-student-records). Synthetic tests cover roll collisions, expired recovery, cross-semester isolation, damaged backups, repeated face matches and diagnostic counts. Real classroom evaluation and the uncoached trial remain deferred. Day 2 is underway.

## Day 2 · Board readiness

The first-load work now prepares Live capture and Enrollment in small steps while Lectures is visible. The expression panel opens on demand. The checkpoint schedule uses a single timeline.

Settings → Board check records the monitor resolution and Windows scaling, saves the sample window, and lists controls flagged at each viewing position. The development display was checked at 1920 × 1080 and 125% scaling. The camera-hidden view now includes a large countdown and connection status. Board checks include a readable follow-up summary. Physical board observations from the desk and last row, glare and touch accuracy remain pending. Keep those entries untested until someone checks them on site.

## Days 1–10 · Teacher experience

| Day | Work | Evidence of completion |
|---|---|---|
| 1 | Review the new register, enrollment, live view and reports with a teacher. Ask them to begin a lecture without coaching. | Time, hesitation points and a ranked list of three problems. Use temporary rosters. |
| 2 | Observe the actual board from the desk and the last row. Record the Windows scaling, resolution, glare and touch input. | Screenshots at the real scale and a marked list of unreadable controls. |
| 3 | Refine the register hierarchy and interrupted lecture recovery. Test empty, busy and multiple interrupted sessions. | A teacher opens the intended lecture and recovers the correct draft, even for repeated subjects. |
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
| 11 | Agree a pilot with faculty. Document who volunteers, how nonparticipants are handled, who can access files and when they are removed. | Written pilot scope, storage location and retention checklist. Use synthetic data if the room is unavailable. |
| 12 | Map the front-corner camera view. Measure face width and focus at front, middle and back seats, with and without glare. | Seat map, frame dimensions, camera height and a list of seats requiring another angle. |
| 13 | Collect five distinct references per consenting volunteer. Keep later lecture photos separate. Aim for a small 15–30 person pilot before a full room. | Reference count, quality rejection reasons and an independent list of enrolled IDs. Do not treat class capacity as a measured test size. |
| 14 | Collect independent roll calls and separate calibration and final-test sessions. Include consenting unenrolled volunteers. | Locked session IDs, counts of absent and present students, and a separate list of visitors. No test photos in calibration or adaptation. |
| 15 | Establish the original-reference baseline. Replay exactly the same views in Fast and Balanced modes. | Precision, recall, false presence count, unresolved rate, run time and peak memory for each mode. |
| 16 | Compare one capture with repeated checkpoints. Include late arrivals and partial outages. | A table of differences by session. Keep the definition of observed presence explicit. |
| 17 | Evaluate the selective mirrored retry with fixed roster, thresholds and images. Record added matches and added mistakes separately. | Paired observations with the retry off and on. Retain opt-in status if results are inconclusive. |
| 18 | Test approved appearance updates using prior dates only. Include eyewear and natural appearance changes where available. | Originals-only versus adaptive outcomes against independent labels. Audit incorrect and ambiguous matches individually. |
| 19 | Evaluate the stability predictor on new identities. Compare its error with a constant baseline and simple image-quality measures. | Held-out error and examples where its advice was misleading. Keep it advisory. |
| 20 | Freeze thresholds on calibration data. Run the locked test once and record every failure, including visitors and low-resolution seats. | Versioned results with denominators and a decision for each optional model. Never lower the cutoff merely to improve recall. |

## Days 21–30 · Reliability, field validation and presentation

| Day | Work | Evidence of completion |
|---|---|---|
| 21 | Use consented paper prints and phone-screen replays plus genuine live captures at several distances. | Counts of eligible crops, skipped crops, false warnings and missed presentations. Keep flags for review. |
| 22 | Run a full 60-minute rehearsal with 10-minute spacing and no manual captures. | Six scheduled checkpoints at minutes 0, 10, 20, 30, 40 and 50 when cameras stay available. Record actual times and memory. |
| 23 | Disconnect one stream, interrupt the test app between saves and simulate report-write failure in a disposable test installation. | Recovery uses only committed evidence, reports missing views and avoids duplicate history and mail. |
| 24 | Test offline startup, slow network, disabled mail and failed delivery using a mock mail server. | DOCX and TXT remain available, raw similarity CSV stays local, no external messages sent. |
| 25 | Run 90–200 roster load tests and compare with an actual volunteer session. Time opening a 1,000-file reports folder. | Separate synthetic and physical measurements. Include device specifications and usable face counts per camera. |
| 26 | Pilot on the actual smartboard with faculty supervision if approved. Keep an independent roll call for comparison. | Teacher observations, anonymized metrics and a discrepancy log. Record untested conditions explicitly. |
| 27 | Resolve the three most important pilot failures. Repeat the relevant cases and check prior tests. | Reproduction and regression evidence for each fix. No new untested features. |
| 28 | Build the offline installer. Test a clean Windows account or second PC. Check the 15-day purge with temporary records. | Clean launch without development Python, empty initial data, correct retention, checksum and rollback notes. |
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

Use N/A when a denominator is zero. Compare identical subjects and sessions in pairs. Do not count augmented images as independent people. Report volunteer count and number of independent lectures. If a feature adds false presence marks, investigate before enabling it. If there is no approved classroom access by day 14, continue the interface and failure tests and label classroom accuracy as unverified.

## Current starting point

The development build includes a revised Windows shell, direct lecture access, camera preview, hidden capture, enrollment photo slots and undo, and sectioned settings. The previous recognition study used ten photos of two people. Its 200 transformed views are only a development experiment. The dates, classroom access and performance goals above are planning assumptions.
