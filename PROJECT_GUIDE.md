# Running a lecture

Start with [Windows setup](DEPLOYMENT.md) if you need to install the app. The walkthrough below uses the same buttons as the classroom workflow. Keep email off during practice.

Press **F11** to switch to the full-screen layout. **Alt+1** through **Alt+7** open the sidebar pages in order. Finish an active lecture before switching pages.

## Practice with two cameras

Open `Practice-Day-2.cmd`. The simulated DBMS class has five fictional students. Select **Both live** and **Start lecture**. Expect three **Present**, one **Review** and one **Not detected**. One student appears in both views and gets one sighting.

Change the mode before each press of **Next 10 min**. Let processing finish between presses.

| Minute | Mode | What to look for |
| --- | --- | --- |
| 10 | Camera 2 frozen | The repeated image is skipped. |
| 20 | Both offline | No new checkpoint. The missing slot remains visible in the report. |
| 30 | Both live | Capture resumes at minute 30. The app doesn't backfill minute 20. |
| 40 | Camera 2 offline | Only camera 1 contributes. |
| 50 | Both live | Two views at the same checkpoint. |
| 60 | Both live | The lecture ends and the results open with names hidden. |

The rehearsal uses scripted detections and temporary files. Close report viewers before exiting. Changes made here don't carry into the regular app.

## Prepare the register

Open the regular app and check the active semester under **Students**. A division and roll number identify a student within that register. Keep rolls as text. `01` and `1` are different keys.

For one student, enter the details in **Enrollment**. For a class, use **Save blank Excel template** or work on a copy of `Class register.xlsx`. Import the first worksheet of an XLSX file or use a CSV with these headings.

```csv
Roll,Name,Division
01,Asha Rao,A
01,Dev Shah,B
```

1. Open the import preview. **To fix** lists problem rows. Correct the source and choose **Recheck file**. The import covers the entire file, including rows outside the current filter. A conflicting name blocks the batch.
2. Open **Students → Pending**. Select a student and choose **Complete enrollment**. Importing a name alone leaves the student unavailable for matching.
3. Capture or upload five distinct reference photos. Check each thumbnail, especially after a mixed upload. Accepted photos stay in the form while you replace rejected ones. **Undo** removes the most recent accepted photo.
4. If a duplicate warning appears, check the existing profile before trying again. The photo quality rating describes the image. It doesn't measure the chance of a correct identity match.

## Set up the room

In **Settings**, enter the subjects and one camera source per line. A USB index such as `0` selects a local device. A stream URL selects a network camera. Camera 1 means the first configured line. Enrollment uses the first USB index, falling back to USB 0 for a streams-only setup.

Choose **Fast** to process each full frame. **Balanced** also searches regions. For a fixed view, `1,0,0,55,55` selects the upper-left 55% of camera 1 in both dimensions. The five fields are camera, left, top, width and height. The last four are percentages. Manual zones replace automatic zones for that camera.

Save settings with **Ctrl+S**. Save before leaving a page that exposes a stream address. The app discards that page when you navigate away.

## Start capture

1. In **Live capture**, choose the subject and open **Select lecture roster**. Filter by division. **Add visible** and **Clear visible** affect only the rows on screen. Clear the filters and use **Selected only** to check the complete class. Save the roster.
2. Choose **Preview cameras → Check framing**. Look for missed faces at the back of the room. The preview checks image quality without matching students or recording attendance. A student seen from two angles can appear in both preview counts.
3. Press **Start lecture**. The default hour has six scheduled captures at minutes 0, 10, 20, 30, 40 and 50. **Capture now** fills a due slot or adds an extra checkpoint. It leaves the next scheduled time in place.
4. **Hide view** conceals the camera image while capture continues. If one camera fails, the other views can still be saved. A frozen or duplicate frame may be skipped. If every feed fails, there is no evidence for that slot.
5. End the lecture or let the timer finish. Wait for the save confirmation. If you saw a recovery warning, check the report before closing the app. A checkpoint that failed to reach disk may still be in memory.

Uploading one classroom photo creates a separate report. It doesn't reproduce the timing evidence of a live session.

### Check classroom regions

**Check framing** pauses a view from each connected camera. Open the camera check panel and select a square, or press Tab to enter the map and move with the arrow keys. A1 is the upper left of that camera image. C4 is the lower right. The same label in a second camera may cover different seats.

| Map | Meaning | What to try |
| --- | --- | --- |
| Green | Faces passed the quality checks without a lighting warning. | Check for occupied seats that have no box. |
| Amber with ! | A face needs attention or the detection count dropped. | Read the selected square for the cause. Try better lighting, focus or framing, then **Resume view** and check again. |
| Grey with a dash | No face was detected there. | Check the view yourself. A missed face and an empty seat can look the same to the detector. |

After adjusting the camera or lighting, choose **Resume view** and run **Check framing** again. Select the same square to compare counts. Press **N** on the map to cycle through warnings and regions with fewer detections. If a face disappears, look at the seats before interpreting a drop in warnings.

The comparison uses only the last check in this preview, for the same camera, resolution, mode and zones. A failed or offline feed loses its comparison. Ending preview or starting a lecture clears it. Other cameras can still report when one fails.

A face can be sharp enough for matching and still have a lighting warning. One face can have several warnings. These counts are face views, not individual students. The preview does not look up identities, save frames or mark attendance.

During a lecture, ClassSense saves aggregate counts for each camera and checkpoint with the existing image measurements. In **Coverage**, select a region for advice. Red indicates a recurring problem. Choose **First warning** to see the checkpoint, time and counts. Use **Previous** and **Next warning** to step through that square's flagged views. **Summary** returns to the lecture totals for the square.

Changing cameras resets the selection. Coverage uses saved measurements without opening student photos. Older lectures still show their available counts, but warning navigation needs a regional breakdown.

## Review a disputed entry

Keep the roster hidden until the display is private. **Show roster** reveals names. **To check** groups Review and Not detected. A student with no usable match may still be visible in a classroom photo.

For example, suppose roll 001 in B disputes a Networks lecture.

1. On the dashboard, press **Ctrl+F** and enter the subject, date or time. You can combine terms such as `Networks 2026-10 09:00`. A reference like `#123456` uses the last six characters of the report stem. Add the date if references collide.
2. Press **Enter** to open a single match. With multiple matches, move between cards with the arrow keys and confirm the correct lecture. **Alt+Up/Down** changes status and **Ctrl+Page Up/Down** changes pages.
3. In **Overview**, search for `=001 @B`. The equals sign requires the exact roll. The at sign limits the division. Use the roll as it appeared in that lecture. A later transfer doesn't rewrite the saved label.
4. Press **Enter** on a unique result or select **View evidence**. Check the face number, camera and checkpoint. **Fit** shows the whole room. **Locate** returns to the candidate. If there is no named candidate, inspect the wider views manually.
5. Save your place if the decision needs a second look. Verify the student and enter the final decision in the college ERP. Corrections in the ERP don't update the face gallery.

In **Research → Face size**, the caption compares processing times on matching image pairs. A positive paired difference means Balanced took longer. The median of the differences can differ from the difference between medians. Older runs without frame identifiers cannot support this comparison.

**Timeline** shows individual observations. **Coverage** divides each image into 12 regions. A usable face passed image quality checks and may still be unidentified. **Camera health** helps explain dark, blurry or missing views. **Compare** shows how approved appearance updates affected the proposals for the same lecture.

### Compare predictions with a roll call

In **Compare**, select **Export roll call**. Fill the `actual` column from an independent list using Present or Absent. Keep `session`, `student` and `division_roll_name` unchanged. Return to the same lecture and choose **Score completed CSV**. The app joins the labels to its stored predictions for the original and adaptive galleries.

The command-line scorer uses a different template that includes the original proposal and observation count. Keep each CSV with the tool that exported it.

## Read the report

| File | Contents |
| --- | --- |
| `data/reports/*.docx` | One roster, photo references and up to three numbered classroom views |
| `data/reports/*.txt` | Compact list by status, including details of missed checkpoints |
| `data/reports/scores/*.csv` | Local technical observations for debugging |

The Word report starts with the photo covering the most distinct matches. The app checks pairs of additional photos for broader coverage. When coverage ties, it favors fewer presentation flags, a higher share of usable faces and better face lighting. A sharp background alone cannot win that tie. Attendance uses every saved checkpoint. **In app** means the relevant view wasn't selected for Word.

If the report warns about conflicting timestamps, check the images manually. Timed rules exclude the affected checkpoint from confirmation. The sighting can still appear in the observation count. A scheduled gap says nothing about who was absent.

Email is optional. Check the subject and recipient before sending. Treat any sent attachment as a separate copy. Deleting a local report cannot recall it.

## Reviewing a result

On the privacy screen, **To check** opens only Review and Not detected cases. **Show roster** clears the search and opens every student. The case number follows the current filter. Press **N** for the next case, **A** for all photos and **Esc** to hide the roster.

For a dark face crop, choose **Brighten** to lift shadows and **Original** to undo it. This changes only the displayed crop. Switching photos resets the adjustment. Recognition, exports and appearance updates always use the original evidence.

The optional masked retry checks detail on both sides of the eye area before hiding the lower face. If either side lacks detail, the retry skips that face. Camera health reports the number skipped. An eye detail check cannot establish whether someone wore a mask.

## Choosing how to confirm attendance

Open **Settings → Recognition**. Standard remains the default. Guarded is an optional rule for live lectures. It excludes presentation-flagged faces and requires consistent checkpoint times. A single strong match must score at least 0.10 above the configured Strong threshold (0.75 at the default). Otherwise it takes two qualifying checkpoints at least 60 seconds apart. If Strong exceeds 0.90, only a pair qualifies. Two cameras at one checkpoint count once. Photo uploads still use Standard.

In faculty review or a saved lecture, choose **Review (1 hit)** to inspect unresolved students with one counted checkpoint. Check other views, especially for late arrivals. Flagged or missing evidence cannot establish absence. The recorded rule travels with the recovery draft and appears in the faculty report.

See the [Day 20 simulation](research/day20-v1/report.html) for the measured trade-off. Its scores are generated from synthetic vectors. They do not predict how a particular classroom will perform.

## Distant seats and duplicate matches

With no manual zones, Balanced checks four overlapping tiles on VGA and larger classroom views. Fast still checks the whole frame once. Extra passes take more CPU time. When the preview finds small faces it suggests a line such as `2,64,56,36,44`. The first number is the camera. The others are left, top, width and height in percent. Try the line in Settings with Balanced and compare the same seats again. Entering manual zones replaces that camera’s automatic tiles.

After overlapping boxes are merged, Balanced checks whether all five facial landmarks coincide within two pixels. Only the higher ranked box survives that check. A duplicate identity or invalid runner-up score in a ranking requires review.

The live lecture keeps at most eight temporary appearance vectors per student, one per qualifying checkpoint. It retains the first four and the latest four. When two cameras qualify, the higher scoring sample wins. This limits the photos considered for appearance suggestions. Attendance still uses all observations. Permanent enrollment and approved updates are unchanged.

## Checking reference photos

The fifth photo completes the set. The average is the arithmetic mean of the five image quality ratings. A separate agreement check flags a photo if fewer than two of the four other permanent samples reach the configured match threshold against it. Inspect the indicated slot before saving. This warning is advisory.

Appearance updates need support from at least three of the five permanent photos. ClassSense checks again inside the database transaction when the teacher approves a sample. A rejected update leaves the previous approved sample intact.

## Repeating an evaluation

Open a saved lecture in **Compare**, export the roll call, fill in every actual status independently and score the completed CSV. **Save metrics** writes two aggregate rows, one for permanent references and one with updates. Use a new filename each time. Keep the completed roll call private. Repeating the same evaluation produces identical CSV content regardless of input row order.

A positive prediction means Present. Review and Not detected are both negative predictions for this calculation. A present student in Review contributes to FN and review_present. An absent student in Review contributes to TN and review_absent. The review columns are subsets, so do not add them to the four outcome counts. Undefined rates appear as N/A.

For threshold trials, the original `label,score` CSV still works. To test the estimated threshold on separate people, add `split,subject_a,subject_b`. Use calibration or evaluation in split. Each group needs genuine pairs with equal IDs and impostor pairs with distinct IDs. Give each person one stable pseudonym across all photographs and derivatives. ClassSense rejects shared IDs across groups. It cannot detect the same person under different aliases.

The held-out counts apply only to the fixed estimate printed beside them. Moving the slider changes the calibration bars. The trial measures pairwise errors, which differ from lecture attendance errors.

## Reading a saved lecture

**Coverage** suggests an adjustment for the selected camera based on the most widespread recurring issue. When some regions are dark and others bright, it suggests local lighting changes before adjusting the entire camera.

**Camera health** shows how often cameras agreed on a match at the same checkpoint. If three cameras match the same person, that contributes one shared match and two extra sightings. The same person can count again at a later checkpoint. This is a count of accepted matches, so it cannot tell you how much floor space the cameras share. Older lectures may have no overlap measurements.

**Model** groups timings by camera and capture mode. Compare runs with similar lighting, class size and settings. Faces/s divides all embedded crops by total processing time. P95 is the time at or below which 95% of the measured views finished. It appears after 20 timed views in that group. A single slow view can still exceed it. These figures measure processing speed. Accuracy needs a separate roll call.

In **Research → Face size**, the caption compares processing times on matching image pairs. A positive paired difference means Balanced took longer. The median of the differences can differ from the difference between medians. Older runs without frame identifiers cannot support this comparison.

**Timeline** shows why a proposal met the lecture rule or needs review. Candidate views can include ambiguous faces. Only accepted matches contribute to the checkpoint count. Multiple angles at one checkpoint cannot satisfy a two-checkpoint rule.

## Recover an interrupted lecture

Open **Review drafts** on the dashboard. Match the subject, semester, start time and checkpoint count. Use **Check draft** before **Save report** if the interruption involved a camera or disk failure.

The check reads every saved image, including those that won't appear in Word. If it identifies a damaged camera view, keep the draft and check the original Windows account or backup. Reopen the list if the draft changed while you were reviewing it.

A successful recovery uses the last saved capture as the end time. It saves one report and sends no email. A failed save leaves the committed draft available for retry until expiry. The app can't recover a lecture that stopped before its first successful checkpoint.

## Maintain a semester

- **Semesters** can start empty or copy profiles and original references. The new semester needs its own rosters. Approved daily updates and deleted records stay behind.
- **Recently deleted** keeps profiles recoverable for seven calendar days. Resolve conflicting roll numbers before restoring.
- **Backups** lets you create and verify a dated snapshot before a bulk edit. Restoring replaces the selected semester's register and creates a safety copy. Recheck saved rosters afterwards.
- **Diagnostics** checks database integrity, unreadable references and stale roster entries. It doesn't repair records automatically.
- **Review appearance updates** shows the original and current crop. Approve only when the identity is clear. **Reset updates** removes the adaptive entries while keeping the original five references.

The app checks for a daily snapshot shortly after startup and every ten minutes while running. Daily and manual snapshots each have a seven-copy limit. The last two pre-restore safety copies have a separate limit. All three groups expire after seven calendar days. Use **Back up now** after an important edit because the first snapshot of the day can predate that edit.

A register snapshot leaves out saved rosters, the recovery bin, lecture history, settings and exports. Keep a separate approved copy of the full data folder and settings if you need to recover from disk loss.

## Evidence and retention

Close other copies of the app before working on the same data folder. Keep the original Windows account available for protected records.

| Location | What persists |
| --- | --- |
| `data/students.sqlite` and `data/terms/` | Main and semester registers, original photos, vectors and approved updates |
| `data/lectures.sqlite` | Proposed results, checkpoint metadata, protected drafts and photos omitted from Word |
| `settings.json` | App preferences, protected camera sources and sender password |
| `data/reports/` | Readable documents. Keep the original DOCX in place for linked evidence. |

The 15-day evidence window covers unfinished drafts, individual face links, local evidence photos and eligible lecture DOCX and score files. Draft age starts at the first save. Recovery doesn't restart the clock. Preview expired items before confirming manual cleanup.

Names, attendance history, TXT lists, backups, monthly summaries and exported copies have separate lifetimes. Windows DPAPI protects selected fields. Anyone who can open a readable report can see its contents. Hiding the roster on screen doesn't restrict access to the files.

## Expression display

Use **Live capture → Expressions → Test expression on photo** for a single image. **Live expressions** samples fresh views when attendance processing is idle. Return to **Checkpoints** to stop sampling.

The GIF represents the most common predicted expression. Ties show a mixed result. Two cameras can count the same person twice. The display cannot establish attention or internal feelings. Expression predictions stay out of attendance decisions, profiles and email.

## Reading Trends

The first charts use the selected lecture. Each bar counts candidate views within a similarity range, including unresolved candidates. The score is a cosine similarity. The camera average counts distinct matched students in each view, including views with zero matches. A wider field of view can raise this average. Older lectures without these measurements have no bars.

The table flags students who were unresolved at least three times and in at least half of up to eight lectures with the same subject, term and student IDs. Check the dates with the teacher before interpreting a pattern. A student might simply have been absent. The enrollment advice checks current permanent photos against one another and current approved updates against those photos at the configured threshold. Review flagged photos before collecting replacements. No records are edited from Trends.

## Running the paired experiments

Run **Run Paired Trials.cmd** on Windows. Open `report.html` in the new `experiments/paired-...` folder. The temporary gallery is separate from the register. Keep the folder together so the links to aggregate metrics, simulated decisions and settings work offline.

The first two manifests list generated identities. Each simulated subject has five original vectors. The prior gallery uses an earlier simulated vector. The contaminated gallery deliberately bypasses approval to test a failure case. The labels for one and six checkpoints both describe the full lecture, including late arrivals.

The image replay uses one bundled portrait and a constructed decoy. These are sensitivity checks. They cannot measure false marks in a classroom. Latency will vary with processor load. Peak memory is cumulative for the whole process. The stability comparison measures prediction error against similarity to an undamaged crop of the same person.

## Day 20 results and optional checks

In **Decision trials**, open **Research results** to switch between normal coverage and a camera outage. Read the false marks alongside correct marks and present students sent to review. The visitor table below comes from a separate run.

* With **Guarded** and **Check matches against other students in this semester** enabled, a close qualifying permanent reference outside the lecture roster can send a match to review. This cannot catch an unregistered visitor by comparing their enrollment.
* **Allow late arrival and camera recovery checks** is off by default. It permits an extra capture 75 seconds after a scheduled checkpoint if a missing camera returns with fresh frames and there is room before the next checkpoint. A first counted match still in review at the final checkpoint can also trigger a last check if time remains. Manual capture cancels a pending check. Regular checkpoints keep their original times.

Run `python scripts/visitor_margin.py` for the repeated-visitor simulation or `python scripts/stability_candidates.py` for the image comparison. Both use temporary galleries. The latter prints JSON on its last line. Neither command updates the bundled results or trains the installed model.

### Reviewing conflicting evidence

In the private lecture review, open an ambiguous face to see if the same pair competed at two or more checkpoints. This hint uses only the current session. It neither stores a second identity in history nor changes the attendance decision.

With Guarded and the semester check enabled, a lone matching camera now defers to review when another camera finds a competing enrollment for that student at the same checkpoint. Two clean cameras still count as one observation. The saved decision is made before the recovery checkpoint is written.

With Guarded, Balanced and mirror retries enabled, an earlier direct match can qualify a borderline dim or small face for a detail retry. Both enhanced views must agree on the original candidate. At most eight faces per image get this retry. The original image, timing requirement and enrollment photos stay unchanged.

Adaptive suggestions need two direct strong samples at least 60 seconds apart. Approval checks the current permanent gallery again. If another profile has become too close, compare the five enrollment photos before attempting an update.

### Reading the experiments

The split calibration CSV now reports Brier error on held-out pairs. Lower is better. Compare against the constant genuine rate from the calibration split. Rates depend on the mix of pairs in the CSV. They never become attendance percentages.

Run `python scripts/attendance_regression.py` to compare the current rules with [the saved baseline](research/attendance-regression.json). Any increase in false marks or undetected present students, or decrease in correct marks, fails the check. It also runs during unit test discovery. Investigate a failure before updating the baseline.

### Day 20 camera study

Run **Run Camera Study.cmd** from the ClassSense folder. The last line gives the path to a printable HTML report. Each run creates a separate folder in `experiments` with the raw counts and a manifest of model, fixture and output hashes. A regression leaves the comparison available and returns a nonzero exit code.

The attendance chart uses synthetic identities. The other charts use the same 42 versions of one bundled portrait per mode. Detection means a box overlaps the target by at least 0.30 IoU. Matching also requires a probable or strong score for the portrait. Face width approximates distance. Tilt is rotation within the image. Neither exercise measures demographic fairness.

### Reviewing changes during a lecture

Private review can point to the previous face number when a different name appears at the same location in consecutive checkpoints. A weaker match far from three recent strong matches may also show a region hint. Both checks are camera-specific. Movement, camera adjustments and people changing seats can explain either warning. A seat never counts as evidence of identity.

The profile quality check lists excluded adaptive samples under **Drift**. With at least six dated updates, the app compares their top-three permanent photo similarity with the median of the first three updates. It excludes runs of three or more samples scoring below both that median minus 0.10 and the Strong threshold plus 0.05. All stored vectors remain intact. This is a conservative heuristic that needs testing with longitudinal data.

**Settings → Lecture → Retry poor camera coverage** is off by default. It checks for fewer than half usable faces out of at least six detections, or a drop below half the previous usable count when that count was eight or more. Affected cameras can retry after 75 seconds, with at most two extra coverage attempts per lecture. Camera recovery and late arrival checks take priority.

### Dense classroom detection

Balanced scans the whole image and its usual overlapping tiles first. With automatic zones, it can revisit up to two areas where at least three small detections cluster. Light mode limits this to one. If all ordinary passes find nothing on an HD frame, the detector can instead try textured regions. Manual zones and Fast mode skip these additional passes.

A new face from a finer scan can contribute at most a probable observation. It cannot confirm attendance alone or supply an adaptive sample. The analysis screen shows extra scan time and raw box counts before filtering. Placement advice uses occupied cells with repeated small faces at three or more checkpoints. The 24-pixel warning is a framing heuristic. It does not change the minimum recognition size.

Run `python scripts/profile_dense.py` to compare Fast, fixed overlapping zones and automatic Balanced detection on 100 repeated face patches. Set `$env:CLASSSENSE_LIGHT='1'` in PowerShell first to reproduce the Light configuration. The script uses the local model and a disposable gallery. It reports median detection and quality-check time after warmup. Each target counts once when its center is inside a usable box containing no other target centers. Repeated patches cannot measure identity accuracy or classroom attendance.

## Day 21

### Presentation checks

A face needs at least 80 pixels on each side to qualify for the passive screen check. A warning needs a score of 0.85 or higher. Verify the indicated face in the photograph. A low score cannot prove physical presence. The Standard rule keeps the warning advisory. Guarded continues to exclude flagged observations.

The report counts checked face observations across all views, including omitted images. If inference stops midway, completed scores survive. The app retries on the next eligible view after 30 seconds. The Word report may use its spare third photo for a warning. The text report lists the checkpoint, camera and face numbers.

### Calibration and model experiments

In Recognition settings, load a split trial CSV with columns `label,score,split,subject_a,subject_b`. Use genuine and impostor pairs in both calibration and evaluation. Keep identities separate across splits. The proposed threshold minimizes calibration false accepts without increasing misses or lowering Match. Preview appears only when the evaluation set also shows fewer false matches without additional misses. Saving remains manual. Use fresh independent data for final validation.

Open **Decision trials → Research results** for the attendance matrix and the four-frame experiment. **Run Camera Study.cmd** generates a new printable chart. The experiment combines four samples with known half-pixel offsets from the same aligned portrait. Real cameras lack these ideal offsets, so live recognition uses the original image path.

For offline stability training, provide a separate dataset with one folder per consenting identity. Run `python scripts/train_stability.py SOURCE --output experiments`. The output is a new timestamped folder containing candidate weights and a comparison against the installed model. No candidate is deployed automatically. The script rejects identical decoded images, but you must still keep one person in a single folder and exclude copies of their photos from other folders. Use at least four portraits per identity for the recognition comparison.

### Investigating attendance proposals

Open private faculty review and choose **Check present** to inspect single-checkpoint confirmations, adaptive or retried matches, conflicts and presentation flags. The reasons describe evidence worth checking. They do not establish that a mark is wrong. **Repeated flags** counts separate checkpoints, including when two cameras see the same candidate at once. Manual corrections still belong in the college ERP.

### Advisory model versions

Use only candidates from your own trusted training runs. Compare two runs with `python scripts/stability_version.py --compare RUN_A RUN_B`. Check the holdout population before comparing errors. The files contain checksums, which do not authenticate the source. Commands below affect the advisory stability score after restarting the desktop app. Research experiments always use bundled weights.

* `python scripts/stability_version.py` shows the active and previous identifiers.
* `python scripts/stability_version.py --activate RUN` validates a candidate and checks that its recorded holdout error improves on this bundled model. This is an explicit local choice.
* `python scripts/stability_version.py --rollback` swaps the selected and previous versions.
* `python scripts/stability_version.py --bundled` resets the selection. Corrupt candidates fall back to the bundled model.

### Day 21 stress tests

Run `python scripts/presentation_study.py` and `python scripts/motion_study.py` for the offline checks. The print and reflection effects are synthetic. The repeated frame is tested against frame history before presentation screening. Neither experiment reads student images.

Classroom recognition processes aligned crops in groups of up to 12. When optional image retries are off, it releases each group after computing the embeddings and quality features. The camera study reuses one isolated engine for the paired image and reconstruction runs.
