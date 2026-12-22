# Student register verification

This run used temporary Windows databases, invented names and synthetic observations. The working development database contained zero students when upgraded. The populated upgrade used test data.

## Repeatable checks

Run from the development directory in PowerShell.

```powershell
.\venv\Scripts\python.exe -B -m unittest discover -s tests
.\venv\Scripts\python.exe -B scripts/check_recovery.py
```

All 45 unit tests passed. Register checks cover leading zeros, repeat imports, conflicting values, removing and reusing a roll, preserving references and updates during migration, saved rosters, protected evidence and draft recovery. A conflicting pair stops the upgrade with the old database intact.

## Six-checkpoint recovery exercise

One camera and six blank 640 × 480 images per lecture. All students except the last received synthetic strong observations at every checkpoint. Divisions A and B share names and rolls when the class contains more than 100 students. The script checks the exported labels and row order, Present and Not detected outcomes, image count, separate score candidates, monthly totals and removal of the saved draft.

| Students | Read draft (s) | Write files and history (s) | Result |
|---:|---:|---:|---|
| 90 | 0.021 | 0.110 | Pass |
| 100 | 0.012 | 0.090 | Pass |
| 150 | 0.016 | 0.147 | Pass |
| 200 | 0.160 | 6.388 | Pass |

These are single observations on the development machine while a separate installer test was running. The slowest run warrants a controlled repeat. They cannot establish typical performance, scaling or recognition accuracy. No live camera, recognition inference, email or smartboard interaction is included in these timings.

## Day 1 additions

The expanded suite passed 50 tests. New cases include reporting multiple bad rows, detecting a conflict with a saved name, importing the exact snapshot displayed, rolling back on a stale preview and reporting formula cells. The temporary GUI walkthrough covered switching between all rows and errors, cancelling, committing, locking pending student fields and keeping photos after declining to switch. The practice walkthrough used synthetic inputs and no email.

```powershell
.\venv\Scripts\python.exe -B scripts/check_register_gui.py
.\venv\Scripts\python.exe -B scripts/day_one.py --check
```

The installer checksum and embedded payload matched the build, and the register walkthrough passed against its extracted source with development Python. The full bundled runtime was not retested on a second Windows computer. Keep the prior intermittent 200-student recovery timeout under investigation.

## Day 1 follow-up · Register performance and stale records

Run `venv\Scripts\python.exe -B scripts/benchmark_register.py` to compare the old row-by-row transaction and the current batch transaction. Each measurement uses a fresh database. Seven paired runs alternate the order. These development-machine medians exclude file parsing, rendering, and enrollment. They are single-run measurements of the benchmark and may vary.

| Register size | Already registered | Previous median, ms | Batch median, ms |
|---:|---:|---:|---:|
| 200 | 0 | 7.72 | 6.97 |
| 200 | 100 | 7.34 | 7.53 |
| 200 | 200 | 0.96 | 0.90 |
| 1,000 | 0 | 10.45 | 8.69 |
| 1,000 | 500 | 10.98 | 10.43 |
| 1,000 | 1,000 | 2.98 | 2.91 |

The largest improvement was the all-new 1,000-row case. The mixed 200-row case was slightly slower. For a typical class, keeping file reads and writes off the interface thread and limiting table rendering are likely more noticeable than the database timings. Existing rows now preserve their original internal keys during review. Saving a pending enrollment or importing an old snapshot after a profile was deleted and replaced is rejected, even if the student details match.

## Day 1 · Final verification of the seven register updates

70 unit tests passed. After a clean extraction of the Windows installer, the packaged source matched the development source. No working data directory or settings file was included. All three walkthroughs passed under the embedded Python runtime.

| Test | Observed outcome |
|---|---|
| Profile transfer | Roll and division edits preserved photos and approved vectors. A conflicting roll was rejected. Affected lecture lists required review. |
| Recovery bin | Recovery returned all five references and approved updates. Another student taking the roll prevented restoration. Undoing a backup restore preserved the deleted record's original expiry. |
| Register snapshots | Truncation, unreadable content, a wrong semester and an invalid vector were rejected. A safety snapshot could reverse a replacement. |
| Duplicate screening | Separate and combined gallery comparisons returned matching rankings on synthetic inputs. Single reused vectors and repeated candidate matches were detected. |
| Capture guidance | The demo image produced an 83/100 quality score and a suggestion to move closer. This is a capture heuristic. |
| Semester isolation | Blank and copied registers, separate rosters, opening the original register, interrupted session recovery and monthly summaries passed. |
| Diagnostics | Tests reported invalid embeddings, unreadable photos and stale roster entries. The restored 200-student test register had zero reported issues. |

The packaged storage test used 200 invented identities, 1,000 synthetic JPEGs of 108 × 108 pixels and generated vectors. One run produced a 17.69 MiB snapshot in 0.42 seconds and restored it in 3.52 seconds including the safety copy. An earlier development run took 36.38 seconds to restore. These are observations under different loads, not a guaranteed speed or a measurement of full-resolution classroom photos.

The packaged walkthrough also exercised camera preview, hidden capture, stopping during inference, two simulated camera streams, five analysis pages, 200-student lecture recovery, a directory with 1,004 reports, partial upload and the expression model. The previous intermittent lecture recovery timeout should still be checked on intended hardware. The installed InsightFace dependency emits a deprecation warning from its alignment library.

Reproduce from the development directory in PowerShell.

```powershell
.\venv\Scripts\python.exe -B -m unittest discover -s tests
.\venv\Scripts\python.exe -B scripts/check_register_tools.py
.\venv\Scripts\python.exe -B scripts/check_class_backup.py
.\venv\Scripts\python.exe -B scripts/smoke_gui.py
```

In an extracted installation use the bundled runtime in place of the development interpreter for the three scripts. The development unit tests are separate. The full app uses the Windows account's local data protection. Losing that account or disk can also make its backups unavailable.

## Day 1 · Enrollment and offline recovery

75 unit tests passed. The register walkthrough exercised Select all, Transfer, the duplicate comparison and the Quality page with synthetic data. Tests checked closest-reference selection, roll conflict rollback, stale selections, retention of scores across deletion and recovery, semester copying and backup restoration. Recovery rejected a damaged backup, a busy app lock and an outstanding SQLite transaction file.

The extracted Windows build matched the development Python sources and contained no data folder. A separate recovery window test restored a damaged temporary register from a local backup. The packaged register and classroom walkthroughs passed, including a cropped enrollment thumbnail and undo. The alignment library still issued a deprecation warning.

A development run with 200 invented profiles and 1,000 synthetic 108 × 108 images produced a 17.71 MiB snapshot in 0.32 seconds. Restore including the safety copy took 3.16 seconds. Undo passed. No class or teacher participated. These tests establish workflow behavior only. Classroom accuracy and usability remain unmeasured.

## Day 1 · Smartboard, enrollment, CPU and directory checks

78 unit tests passed. The Windows walkthrough exercised full-screen entry and exit with a selected student, touch-style selection, sorting in both directions, word search, clearing filters, transfer and Next pending. The extracted build passed the register, recovery and simulated classroom walkthroughs. Light mode also passed the simulated classroom walkthrough in development.

The benchmark used one sample face repeated twelve times and a synthetic gallery. These are medians over three runs after warm-up on one development PC. The working set was observed after the Balanced run.

| Mode | Inference threads | Fast | Balanced | Working set | Peak |
|---|---:|---:|---:|---:|---:|
| Standard | 8 | 1.14 s | 1.67 s | 515.4 MiB | 607.0 MiB |
| Light | 2 | 3.06 s | 3.97 s | 468.1 MiB | 606.2 MiB |

Choose standard for speed on this PC. Light trades processing time for a smaller inference thread pool and reduced preview work. Peak memory was similar. CPU utilization, teacher task times, actual smartboard touch behavior and classroom recognition accuracy remain unmeasured. The InsightFace alignment dependency emitted a deprecation warning.

## Day 1 · Search, enrollment queue and backup checks

81 tests passed. Four filter changes on 200 invented rows took a median of 110 ms before row reuse and 39 ms after in the same development walkthrough. A separate standalone run during packaging took 102 ms. Timing varies with load. Run scripts/benchmark_directory.py for the standalone check.

The Windows walkthrough saved a two-person selection in displayed order while leaving an unselected student pending. The camera test ensures repeat reads of one frame object skip inference until the reader publishes a new frame. This does not detect replayed content. Backup verification accepted a valid snapshot, rejected a truncated snapshot and left the primary file unchanged. A semester with a missing database was restored from its remaining backup. The packaged classroom, recovery and register walkthroughs passed.

## Day 1 · Lecture setup and preview

87 unit tests passed. The simulated Day 1 rehearsal and the extracted Windows build passed register, recovery and lecture checks. The roster walkthrough tested hidden selections, reset, selected-only filtering and the choice to keep or remove unavailable entries. A 200-record example correctly counted 50 visible picks and 100 hidden picks.

A camera offline during framing was available when the lecture started from paused preview. Both streams supplied the first checkpoint. Preview made no gallery query during the framing test. Checkpoints returned when leaving the framing panel. The preview tile tests also covered disconnection, blanking, reconnect and resizing only changed camera tiles.

Four synthetic 1920 × 1080 BGR arrays occupied 24,883,200 bytes. Once the caller released them, the preview held no strong references to those arrays. Its combined image buffer occupied 1,555,200 bytes. This measures only that buffer. Camera readers, the GUI and recognition also use memory.

One Balanced test configured a full-frame zone, two copies of one region and a tiny region. The detector ran once on the whole frame and once on the usable region. Real camera lag, classroom recognition accuracy and teacher usability remain unmeasured.

## Day 1 · Tab navigation and visual refresh

Run scripts/check_navigation.py in the development environment or extracted build. It uses temporary student records and a mock recognition engine. At a 990 × 590 logical window size it times three rounds of seven page changes through a Windows GUI update. These figures include first visits and revisits. They do not measure camera startup or actual smartboard touch latency.

| Run | Median across 21 changes | Repeat median |
|---|---:|---:|
| Development before page reuse | 310 ms | not recorded |
| Development with page reuse | 89 ms | 84 ms |
| Extracted Windows build | 112 ms | 109 ms |

First visits remain sensitive to machine load. Opening Live capture for the first time took 563 ms in the packaged run. Tests checked single-page visibility, preserving search, invalidation after registration, sensitive settings, saving unopened sections and cancelling or discarding enrollment. 87 unit tests and the Day 1 rehearsal passed. A development smoke run exceeded the report recovery timeout. The repeat and extracted Windows walkthrough passed, including interrupted lecture recovery. Continue tracking this intermittent issue.

## Day 2 · Display and first visits

The extracted Windows build passed check_board, check_navigation, check_register_tools and smoke_gui. All 87 development unit tests passed. The rehearsal and a separate immediate-switch check passed. Opening a partially built Live capture page finished it on demand. A changed register invalidated an unfinished Enrollment page.

The navigation script waits for idle preparation on Lectures. In one packaged run first visits to Live capture and Enrollment took 196 and 224 ms respectively. Across three rounds of seven page changes the median was 82 ms. The repeat median was 77.5 ms. The previous packaged benchmark did not wait for idle preparation. These observations do not establish immediate startup latency or physical smartboard performance.

The Windows test display reported 1920 × 1080 with 125% Windows scaling and zero touch points. The sample window was captured at 1150 × 700 pixels. Test input flagged one unreadable last-row label and preserved untested ratings. These inputs were simulated. Do not treat the test screenshot or ratings as classroom evidence.

## Day 2 · Board layout and lecture clock

90 unit tests passed. The board test ran in separate Windows processes at simulated app scales of 85%, 100%, 125% and 150% with the minimum 850 × 530 logical window. Target, touch, glare and footer controls fit. The physical display remained at 1920 × 1080 with Windows scaling at 125%. Run scripts/check_board.py --scale 1.5 to repeat the largest case. Checks include a simulated unreadable label, a glare finding and a mouse-only input result.

The hidden camera view uses the existing lecture timer. Tests cover hour boundaries, processing a capture, the last scheduled interval and the end of the lecture. The GUI test simulates a loss of both cameras and checks that returning to video removes the countdown. Real desk and last-row observations remain open.

### Day 2 · Software display checks

Run `scripts/check_display.py` in the project Python environment. It checks both preview ratios and verifies that all four text lines fit without overlap at five sizes across seven cases, including a 24-hour lecture. The navigation check saves the hidden startup preference to temporary settings. The GUI rehearsal rejects any preview draw on hidden startup and checks capture, history and subsequent reveal.

### Day 2 · Checkpoint timing

The schedule tests simulate a 60-minute lecture with delayed frames, manual capture, outages, retries and a partial final interval. The navigation check edits both invalid and valid intervals. The display check advances through 3,600 simulated seconds and verifies the same four canvas items are still present with updated text. This is a rendering regression check, not a real-time endurance measurement.

### Day 2 · Faculty review and evidence

Run `scripts/check_result_review.py` for a generated 4K color image, 200 synthetic students, duplicate rolls across divisions and two cameras. The rehearsal checks the face numbers, missing candidates, damaged image fallback, zoom bounds, filter results, privacy shortcut and unchanged attendance. Run `tests/test_schedule_coverage.py` via unittest discovery for missed intervals and recovered drafts.

### Day 2 · Repeated frames

The frame history tests cover copied pixels, changed pixels, returning loops, independent cameras and release of source arrays. The two-camera GUI rehearsal submits an identical copy from each reader and verifies recognition is skipped. It then changes one camera and checks the exported DOCX identifies the other camera as repeated.

### Day 2 · End-to-end lecture rehearsal

Run `Practice-Day-2.cmd --check` from the checkout or extracted application. The script checks the five-student roster, deduplication across overlapping views, the two-camera outage sequence in the README, the hidden result cover and the generated Word report. The process uses temporary data and no real cameras. The scripted detections are a workflow fixture. The separate smoke_gui test uses the recognition engine.

### Day 2 · Report navigation

Tests in `test_report_links.py` read the saved Word XML and verify internal references, camera-local face numbers, the fallback for students without candidates and portrait image dimensions. Run `scripts/check_recovery.py` to exercise recovered exports with 90, 100, 150 and 200 synthetic roster entries. These checks do not automate the Microsoft Word client.

### Compact faculty reports

The compact report tests cover overlapping cameras, unknown faces, a student visible only in an omitted photo, saved and restored image order, older Word files and the 15-day cutoff. The practice lecture keeps eight camera views and embeds two images. The recovery benchmark checks six stored views per class with two embedded photos for 90, 100, 150 and 200 students.

### Day 2 · Saved lecture navigation

Run `scripts/check_saved_review.py` to test 200 synthetic roster entries and 12 camera views. The test checks direct navigation from a filtered roster, candidate navigation, delayed photo reads, clearing stale highlights and resetting the view when switching lectures. The overview and camera summaries must work without decoding individual face records.

### Day 3 · Register and recovery

Run `scripts/check_draft_review.py` to exercise the empty register, three interrupted lectures with the same subject, an unreadable header, a busy worker, a simulated write failure and a double submit. The check confirms that only the selected draft becomes a report. No student files, cameras or mail accounts are required.

With 1,000 synthetic lectures and 200 observations each, the median first-page SQL query fell from 114.03 ms to 2.49 ms in five local runs. The Needs review query fell from 111.59 ms to 2.40 ms. These measurements cover the database operation only.

### Day 3 · Register navigation

The draft review rehearsal also creates 27 saved lectures with repeated subjects and times. It checks the second page of a filtered register, opens the reused card, verifies the exact lecture ID and visible student, then resets the filters. The unit tests cover literal search, combined time and term queries and status counts across the whole roster.

### Day 3 · Draft integrity

The recovery rehearsal searches by draft reference and verifies a damaged early camera image cannot produce a report. A separate readable draft remains available for export. Unit tests cover the 15-day cutoff, changed view counts, partial camera coverage and missing checkpoint numbers.

### Day 3 · Switching saved lectures

The saved review test blocks loading the entire session list, replaces pending searches, checks the empty state and cycles through both unresolved statuses. The draft review test checks paging and filter carryover in the lecture picker. In a local five-run comparison with 1,000 synthetic lectures of 200 students each, median construction and initial layout of Lecture analysis took 168 ms before direct lookup and 85 ms afterwards. This measurement excludes recognition and photo loading.

### Day 3 · Saved review places

The saved review rehearsal reopens an analysis window against a fresh history connection, checks the selected student and second matching camera image, and verifies that clearing the saved place leaves attendance unchanged. Unit tests exercise replacement, invalid references, protected storage, per-lecture isolation, filtering and the 15-day cutoff.

### Day 3 camera comparison and roster search

Run `scripts/check_saved_review.py`. With 200 fictional students, verify that an unchanged search skips the roster refresh, a broader search keeps the selection and a conflicting search clears it. Check that 12 matching views span six checkpoints, switching angles preserves the student, and missing or single-camera evidence cannot jump to a different checkpoint.

### Day 3 recognition, coverage and memory checks

Run the unit tests in test_optimization, test_compact_report and test_analysis. These cover stable top-two ranking, quality ties, recurring low-quality grid regions, failed writes and a 60-view lecture with post-export retrieval. Run scripts/check_saved_review.py and scripts/check_result_review.py for the evidence windows. These software checks do not measure classroom recognition accuracy.
