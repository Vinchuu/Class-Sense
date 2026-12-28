# ClassSense | Classroom attendance

A Windows desktop application for preparing a faculty review report from periodic classroom photographs. The teacher verifies the observations and records attendance in the college ERP.

See the [30-day project plan](MONTH_PLAN.md) for the teacher workflow, recognition experiments and software simulations.

## Day 2 · Simulated lecture

Run [Practice-Day-2.cmd](Practice-Day-2.cmd) in the development folder or installed app. It opens Live capture with DBMS selected and five fictional students. It uses a disposable register, two drawn camera angles and scripted recognition decisions. No camera, email account or model download is needed. Close the app to discard its temporary files.

1. Choose **Start lecture** with **Both live**. The example has three present, one for review and one not detected. Both cameras see one of the same students. That student receives one observation per checkpoint.
2. Choose each mode below, then press **Next 10 min** once. Let the current checkpoint finish before advancing. The clock moves in steps, allowing seven seconds for partial camera connections.

| Minute | Mode | Expected evidence |
|---|---|---|
| 10 | Camera 2 frozen | The repeated view is skipped. |
| 20 | Both offline | No checkpoint is added. |
| 30 | Both live | Recording resumes at the current slot. |
| 40 | Camera 2 offline | Only camera 1 contributes. |
| 50 | Both live | Two views are recorded. |
| 60 | Both live | The lecture ends and opens faculty review. |

3. The report should show five of six scheduled checkpoints and two selected photos from eight saved views. **Show roster** opens the evidence viewer through **View evidence**. Check the Review and Not detected cases. Press Esc to hide student details.

To test a duplicate source, choose **Duplicate feed** after minute 50 and press **Capture now** once before ending. Both cameras supply the same image. Only the first contributes to this extra checkpoint. The report identifies the copy and shows two selected photos from nine saved views.

This demonstrates the workflow with scripted inputs. It cannot measure face recognition accuracy. Use the normal launcher for the real recognition pipeline.

## Day 2 · Lecture display

In **Settings → Lecture**, edit the lecture length or capture interval to see the planned times before saving. Long schedules show the count and final checkpoint.

Open **Settings → Lecture → Display preview** to switch between six sample states in 16:9 or 4:3. The preview uses the live clock renderer with fixed sample times. It opens no camera and creates no attendance records.

Select **Start lectures with the camera view hidden** and save settings to show the countdown immediately. Scheduled captures continue. **Show view** reveals the feed during that lecture. Manual camera preview remains visible. The setting defaults to off.

Run `python scripts/check_display.py` with the project environment for automated layout checks. These simulations do not measure real-room accuracy, glare or touch response.

## Optional board check

Open **Settings → Board check** and move the sample window onto the classroom display. Read each row from the desk and the last row. Rate the two positions separately, record glare, then tap the three targets and choose the touch result. Leave anything you could not observe untested. A mouse click can activate a target and does not prove touch support.

Choose **Save local check** to save the sample window at its displayed pixel size and a JSON checklist under the local data/board_checks folder. **Open folder** shows that run. Each save creates a separate folder. Open summary.txt for the desk and last-row checklist, glare and touch observations and follow-up suggestions. A ! marks hard-to-read items. No camera is used. The screenshot covers the sample window, not the entire display. Keep this window unobstructed. These local checks remain until manually removed.

During a live lecture, use **Hide view** to replace the camera image with the remaining lecture time, next capture and connected camera count. Missing cameras appear in amber. The clock uses the existing lecture schedule. **Show view** returns to video. Hiding the preview does not stop capture or hide other panels.

## Moving between screens

Click a sidebar item or press Alt+1 through Alt+7 in sidebar order. Selecting the current page keeps your place. The app reuses pages while their data stays current, so searches and filters can survive a trip to another tab. Changes to the register, lecture history or saved settings can refresh the relevant pages.

Save settings to apply edits. Leaving Email or Subjects returns Settings to the Lecture section. Leaving with a stream address exposed discards the settings page, including unsaved edits, to avoid showing that address again. Leaving Enrollment stops the camera and clears temporary photos after confirmation. A running lecture still needs to finish before you switch pages.

## Windows installation and analysis

See [Deployment and analysis](DEPLOYMENT.md) for the Windows installer, camera diagnostics, coverage maps, evidence timeline, presentation checks and paired evaluation. Open Dashboard → Lecture analysis after a lecture.

Rebuild on the development PC using the existing Python 3.14 environment and .NET Framework compiler. Refresh the runtime cache whenever installed dependencies change.

```powershell
.\venv\Scripts\python.exe -B scripts/package_windows.py --runtime
.\venv\Scripts\python.exe -B scripts/package_windows.py
```

## Start the development copy

Open **run_app.bat** in this folder. The development environment on this PC uses Python 3.14 and the installed system packages. The two local models are in `models/buffalo_l`. Keep the venv, data and settings for this copy separate from other project versions.

For a fresh Windows environment with Python and Tk installed, create a virtual environment and install the dependencies. This project uses the InsightFace 0.2.1 model path convention.

```powershell
py -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\run_app.bat
```

### Model files for a fresh clone

This repository contains the application source, the blank register template and the small experimental quality predictor. Obtain the following third-party model files separately under their applicable terms and put them in place before launching or packaging. The first two support face detection and recognition. Packaging requires all four.

- `models/buffalo_l/det_10g.onnx`
- `models/buffalo_l/w600k_r50.onnx`
- `models/expression/facial_expression_recognition_mobilefacenet_2022july.onnx`
- `models/anti_spoof/anti-spoof-mn3.onnx`

Keep photos, filled registers, camera addresses, settings, reports and backups outside version control. Use a new filename when filling in the tracked blank template.

## Checking cameras before a lecture

Choose **Live capture → Preview cameras → Check framing**. The paused view shows a row for each camera with its resolution and usable face views, or an offline message. A face visible to two cameras counts in both rows. These counts describe the image quality and cannot establish student attendance. The check runs without matching students or saving evidence.

Fast mode uses the whole frame. Balanced mode also checks configured zones or automatic overlapping zones on large frames. If fewer zones run than expected, check for duplicate zones, zones covering the whole image or crops smaller than 32 pixels on either side. Choose **Resume view** to return to the schedule. Starting a lecture from the paused check reads current frames.

## Reviewing lecture rosters

In Live capture, choose a subject and open the roster. Filter by division or type words from a name and roll in any order. **Add visible** and **Clear visible** affect the displayed rows. Check the count selected outside the current view. Clear the search and choose All divisions before using **Selected only** to review everyone. **Reset selection** restores the original available names until you save.

The count awaiting photos covers the selected division, including students outside the search results. They cannot be matched yet. If a saved student is unavailable, you must confirm their removal when saving. If the register or roster file changes while you edit, reopen the roster first.

## Day 1 · Managing student records

**Students → Edit profile** changes the name, roll or division while preserving the student's internal key, original photos and approved updates. A transfer or roll change blocks affected saved rosters until someone opens and saves them again. Remove students who have changed class before saving. Historical lectures retain their original labels. To assign a roll to a different person, remove the old registration and create a new one. Editing the name would keep the original person's photos.

Use **Full screen** in the sidebar or press F11 to enlarge navigation text and table rows. Exit with the same button or Escape. This keeps the current page and selection.

Use **ClassSense Light.cmd** to limit the face models to two CPU threads and smaller batches and slow preview refresh. Light mode starts automatically with four or fewer available logical processors. Camera capture resolution and recognition thresholds stay unchanged. Processing may take longer.

Choose **Next pending** in Enrollment to cycle through pending records. Verify the name, roll and division before collecting photos. The button clears the search and locks while capture or validation is in progress or photos are unsaved. Guided capture waits two seconds initially and after rejection, then 1.35 seconds after each accepted shot.

In **Students**, tap the boxes in the Pick column to select several students without a keyboard. Tap a column heading to sort, then tap again to reverse. Search words can appear in any order. Clear resets search and filters. Changing filters clears the selection.

For a group, filter **Students** to Pending, sort the list, pick two or more students and choose **Enroll selected**. The queue follows the displayed order. Saving closes the camera, clears the photos and selects the next pending student. Verify their details before restarting the camera. End queue returns to the full register. Leaving enrollment ends the queue. Saved enrollments remain in the register. A stalled camera frame is processed only once until the reader publishes another frame.

**Students → Transfer** appears when you select multiple rows with Ctrl or Shift. Select all or Ctrl+A selects the visible students. Confirm the new division. A conflicting roll or changed profile cancels the whole transfer. Review the affected rosters afterwards.

Enrollment thumbnails crop around the detected face. The five full photos remain the protected originals. When a possible duplicate is rejected, open **Review possible duplicate** privately to compare it with the closest stored photo for the suggested profile. A shared smartboard will show both pictures to anyone in view. Close the comparison and verify the registration before retrying.

**Students → Register tools** opens five controls for the active register.

| Control | How to use it |
|---|---|
| Semesters | Enter the academic start year and semester number. A new register starts empty unless you tick the copy option. Copying includes pending profiles and the original protected photographs and vectors of enrolled students. Rosters, adaptive updates and deleted records stay behind. Choose Main register to reopen the original data. |
| Recently deleted | Select a profile and restore it within seven calendar days. A conflicting roll blocks recovery. Removing it from recovery does not erase previous backups, earlier semesters, reports or email. |
| Backups | Select Back up now before a bulk change. Use **Verify selected** to check a dated backup and count profiles and photos without changing the register. Select a dated backup to replace only this semester's active register. A safety snapshot is made before replacement. Check rosters afterwards. |
| Quality | Compare rated student counts, photo counts, mean and lowest ratings by division. Common suggestions indicate what to improve during capture. Older profiles without saved ratings are excluded. |
| Diagnostics | Check SQLite integrity and links, incomplete reference sets, unreadable photos, invalid face vectors, roster membership and lecture database integrity. This scan reports counts. It does not repair files, measure recognition accuracy or compare the saved photos to the named students. |

If ClassSense cannot open a damaged register, close it and run **Recover register.cmd** under the same Windows account. Choose a register and an existing local backup. The recovery list also includes semesters whose database is missing if their backup folder remains in place. The tool validates the backup and preserves the current database as a sensitive student file named previous-*.sqlite before replacement. Changes since that backup and the recovery bin are absent from the restored database. Reopen the app and review rosters. If pending SQLite transaction files block recovery, preserve the entire folder for manual recovery.

The app checks for a daily snapshot of the nonempty active register shortly after startup and every ten minutes while running. It keeps up to seven snapshots from the last seven calendar days. The first snapshot of the day may predate subsequent edits. During restoration, the status shows validation, photo counts and the safety copy stage. Undo by restoring that safety copy. A previously deleted student stays hidden from Recently deleted while present in the active register. Undo makes the recovery entry available again until its original expiry. Use **Back up now** after an important change. The same Windows account is needed to read protected files. A local snapshot cannot protect against disk loss. Register backups omit the recovery bin, roster files, lecture history, settings, exports and emailed copies. Keep a separate approved backup of the complete data folder. Old semester registers remain until separately retired.

The original register stays in `data/students.sqlite`. Each new semester owns a directory under `data/terms`. The active selection persists across restarts. Subjects and email preferences are shared. Named semesters appear in new reports, history searches and monthly summaries. Legacy pickle entries remain available only in the main register. The practice launcher deliberately uses a simulated register. Use the regular app to access these tools.

**Enrollment → photo quality** gives each accepted image a score out of 100 based on face size, focus, lighting, detector confidence and approximate turn angle. Tap a thumbnail for its weakest factor. Saving the enrollment also saves its five ratings and suggestions. They are not probabilities of a correct match and do not change attendance. Undo removes the last shot and its rating.

An individual strong gallery match or nearly identical reference vector blocks a new duplicate. On photo five the app also looks for the same separated candidate at the configured match threshold in at least three images. Check the student directory before retaking uncertain submissions. Similar-looking students and poor lighting may cause false alerts. Validate this rule on independent volunteer data before relying on it.

## First lecture

1. Open **Settings**. Add subjects and optional faculty addresses. Email starts disabled. Leave it off while testing.
2. Enter one camera per line. Use a USB device number such as 0 or a stream URL. Camera 1 refers to the first line. Select Fast for full-frame processing or Balanced for additional region detection.
3. Open **Enrollment**. Enter a roll number, name and division, or import the first worksheet of an XLSX file or a CSV. Use the column names below. Set roll numbers to text in Excel to preserve leading zeros.
4. Select a pending student, or choose Students → Pending → Complete enrollment. Take five distinct photos using the camera, guided capture or uploads. Check the five thumbnails. Undo removes the last accepted photo. A mixed upload keeps good photos in the form while you replace rejected ones. Save the profile. Register import alone creates a pending record.
5. In **Live Capture**, choose a subject and open **Select lecture roster**. Filter by division or name, add visible students from any number of divisions and save. The saved roster belongs to that subject. Check it before teaching another division.
6. Choose **Preview cameras → Check framing**. A paused view shows green and amber boxes for detected faces. Check the back row for missed seats. Preview uses detection and quality checks without recording attendance. Resume or start the lecture. **Hide view** hides the camera while capture continues. The default duration is 60 minutes with a checkpoint every 10 minutes starting at the beginning. **Capture now** takes an additional checkpoint without shifting future times. If one is already due, it counts for that checkpoint. After a camera outage, the next fresh capture resumes the schedule without replaying missed checkpoints. A single uploaded image creates its own report.
7. End the lecture or wait for the timer. Wait for the save confirmation. Results show totals first. Use **Show roster** or **Review appearance updates** when the display is private. Only approve a new sample when the pictured people match.
8. Open **Reports** to inspect the DOCX with numbered classroom photographs. Use the TXT roster for a compact list. The college ERP remains the official attendance record.

Open a register to review it before importing. Use **To fix** to see all problem rows, correct and save the source file, then select **Recheck file**. The preview displays up to 100 rows per page. Import uses the complete reviewed snapshot, including other pages. **Import** adds only new students. Existing photos and records stay unchanged. Excel formulas in required columns must be pasted as values. To change students during photo collection, select a different student in the dropdown and confirm discarding the current photos.

Use **Save blank Excel template** in Enrollment to start a register. Each division and roll pair identifies one current student. Use distinct division names such as SE-A and TE-A for different years. Keep leading zeros consistent because 01 and 1 are distinct text rolls. A repeated import of the same record is safe. Conflicting names stop the whole import. A missing or stale lecture roster must be corrected before capture.

Before updating an existing installation, close the old app and back up its data directory. The first run upgrades the register, saved rosters, lecture history and unfinished sessions on the same Windows account. Resolve duplicate division and roll pairs in the original register first. Existing exported documents and sent attachments stay as they were. Generate new evaluation templates for upgraded sessions.

```csv
Roll,Name,Division
01,Sample Student,A
01,Example Student,B
```

## Facial expressions

Open **Live capture → Expressions** and choose **Test expression on photo** to try an existing photo without enrollment, a camera, or an attendance report. Returning to Checkpoints switches off expression sampling. Enable **Live expressions** to sample fresh camera views about five seconds after each analysis. Attendance processing takes priority. The panel displays a GIF for the most common classified expression and a mixed icon for a tie. Small, blurred or low-confidence faces appear as uncertain.

The display counts face views across cameras, so one person can appear more than once. The predictions describe visible expressions. They cannot establish attention or a person's internal feelings. Expression results stay in the panel and are excluded from student records, attendance decisions and email.

The local [OpenCV Zoo MobileFaceNet model](https://github.com/opencv/opencv_zoo/tree/main/models/facial_expression_recognition) lives under models/expression. It uses a 112 x 112 aligned RGB face and seven expression categories.

## Storage

- `data/students.sqlite` holds registrations, five original photos and vectors per enrolled student, and approved updates. Windows DPAPI protects the photo and vector fields for the current Windows account. The sender password and camera source list also use DPAPI in settings.json.
- `data/lectures.sqlite` stores proposed session results. The dashboard and monthly summary use this history. Removing an exported document retains its history.
- `data/reports` contains readable DOCX and TXT files. Technical scores are separate CSVs under `scores`. The app checks local lecture DOCX and score files for 15-day expiry on startup and daily while running. TXT reports, monthly summaries and email copies have separate lifetimes.
- Student names, identifiers, attendance history and exported documents are readable by anyone with access to those files. The application currently has no individual faculty sign-in. Use a dedicated Windows account.
- Live Capture saves completed checkpoints in the same SQLite database. Windows DPAPI protects the draft roster, detections and JPEGs. Successful report storage clears the draft. Unfinished drafts expire 15 days after their first save. Run one copy per data folder under the same Windows account.

## Find a saved lecture

Search by subject, term, ISO date or time. Combine words in any order, for example `S2 DBMS 09:00 2026-10`. Both start and end times are searchable. Each card also shows a short reference such as #123456 from the last six characters of its report filename before the extension. Combine this with the date or subject if two references match. The register displays 12 lectures per page and shows the time range on each card.

**Needs review** includes both **Review** and **Not detected**. Choose either status separately to narrow the list. Opening a lecture carries the review filter into its roster. **All present** finds lectures where every student was marked present. **Reset** clears the search and returns to the newest page.

## Recover an interrupted lecture

**Check draft** reads saved images one at a time in the background without exporting a report. It shows the image count, checkpoints with recorded missing cameras and gaps in checkpoint numbering. The selected draft displays the local expiry time. These checks cover available records only. They cannot reconstruct an unsaved checkpoint.

**Save report** checks every image again, including views omitted from the compact Word document. If an image cannot be read, the error identifies the checkpoint and camera. The draft stays available within its original 15-day retention window. If its view count changed while the list was open, reopen Review drafts to see the current version.

After an interruption, reopen the application. Open **Lectures → Review drafts**. Search by subject, term, date, time or the eight-character draft reference. Select a row and compare the start and last saved times, roster size, checkpoints and camera views before choosing **Save report**. The draft list hides student names and photos. If saving fails, the draft stays available for retry. An unreadable draft is disabled so other sessions remain accessible. The recovered report is local only. Its end time is the last saved view. Check for missing observations before entering attendance. Recovery omits expression data and appearance suggestions.

An interruption before the first successful checkpoint, an in-progress camera view or a failed checkpoint write can leave missing evidence. If a recovery warning appears, finish the lecture and verify that the report saved before closing. Single photo uploads can be repeated from the original file.

## Working with large classes

- Enrollment uses the first USB index listed in Settings, falling back to USB 0 when the lecture uses only streams. Camera I/O runs in a background reader.
- Use **To check** in the lecture results window to show Review and Not detected together. Search by roll, division or name. The observations column counts checkpoints across cameras.
- Use Reports to search by subject, date or filename. Select a row and press Enter to open it. Deleting an export leaves the lecture history in place.

## Validation

Run from the development folder.

```powershell
.\venv\Scripts\python.exe -B -m unittest discover -s tests -v
.\venv\Scripts\python.exe -B -X utf8 tests/test_system.py
```

The second command runs a blank-frame model check. Add `--camera` only when ready to test a connected camera.

Run the following individually with the board on its normal power profile. These use a sample photo and temporary test data. Neither opens a physical camera or sends email.

```powershell
.\venv\Scripts\python.exe -B -X utf8 scripts/smoke_gui.py
.\venv\Scripts\python.exe -B -X utf8 scripts/benchmark.py
```

The GUI check covers simulated camera snapshots, a stop during recognition, draft recovery, 200 roster rows, a large reports folder, enrollment and the expression panel. The benchmark prints process memory, shortlist latency and median recognition times after a warm-up. It uses twelve copies of one sample face in a 1080 × 810 image. These timings do not measure accuracy or capture latency for a classroom.

## Classroom trial

Export the latest lecture. To select an older one, add `--session` followed by its report filename without extension.

```powershell
.\venv\Scripts\python.exe scripts/evaluate.py --export data/trial.csv
```

Keep the export untouched. Copy it to a separate file and fill in the actual column of the copy
using an independent roll call. Use Present or Absent for every student. Leave the session,
student, proposed and observations fields unchanged. Sorting whole rows is safe.

```powershell
Copy-Item data/trial.csv data/review.csv -Confirm
```

After completing the copy, compare both files before scoring.

```powershell
.\venv\Scripts\python.exe scripts/evaluate.py --score data/review.csv --against data/trial.csv
```

The comparison detects missing or unexpected students, changed proposals and changed counts.
It cannot verify whether a human label is correct. Scoring without `--against` still works and
prints a coverage warning. Delete both private CSVs after the review period.

See [Project explanation](PROJECT_EXPLANATION.md) for the decision rules, experimental limitations and calibration procedure.

## Experimental recognition tools

Enable **Retry borderline faces with mirrored ArcFace views** in Settings and save. Its default is off. Dashboard → Lecture analysis → Camera health shows retry counts and median estimated stability. The stability predictor works independently of retries. See PROJECT_EXPLANATION.md and models/quality/experiment.json for evaluation details.

For development, use a consented dataset with a separate directory per identity and at least five distinct single-person portraits per directory. Verify the labels and remove near-duplicates. The script sorts identity folders and holds out the final group for stability evaluation. It ignores photos at the dataset root. Reproduce on this PC using the commands below. Training requires scikit-learn 1.8.0 in the development environment. Deployment uses NumPy for inference.

```powershell
.\venv\Scripts\python.exe -B scripts/train_stability.py "..\att images" --output build/candidate
.\venv\Scripts\python.exe -B -m unittest discover -s tests
```

Use a fresh output directory for a new experiment. The installed app reads models/quality/stability.npz at launch. Training writes weights and aggregate metrics only. Keep an independent final test set separate from development images.

## Day 2 · Evidence coverage

New live lectures show how many scheduled checkpoints had at least one usable view. The DOCX and text reports list gaps separately from missing individual cameras. An extra manual capture increases the observation denominator but cannot fill an earlier gap. A manual capture taken when a checkpoint is due counts toward that slot. Check the photo headings for the source and scheduled minute.

An early stop only includes checkpoints due so far. Recovered lectures use the last saved capture as the cutoff. Older drafts and single uploads have no schedule estimate. If no usable photo exists, the app reports that no report was generated. Missing evidence does not establish absence.

## Faculty review on the smartboard

After the report is saved, the summary shows separate totals for Present, Review and Not detected. Names and photos start hidden. Open **Show roster**, filter by status or search by division and roll, then select a row and choose **View evidence**. Enter and double-click also open a selected row.

**Related faces** links each candidate to the checkpoint, camera and numbered face in the original view. These are suggestions for manual checking. **All photos** shows the classroom pictures, including images with no detected faces. Use the arrow keys or Previous and Next. Zoom with the wheel or + and −, drag to move, and choose Fit to reset. Double-clicking zooms around that point.

Press **Esc** or **Hide** to cover the roster and release the displayed photo. The review viewer uses the current lecture in memory, creates no extra files and does not edit attendance. The separate appearance update workflow still requires an explicit approval. Closing the review window leaves the exported documents available.

### Repeated camera frames

During a live lecture the recognition worker checks for identical decoded pixels across all camera feeds before inference. A delayed copy of a recorded view cannot supply another checkpoint. Within the same checkpoint, Balanced mode can process distinct camera zones on the same image. Each student still receives at most one observation per checkpoint. Only fingerprints are kept for this comparison, in memory for that lecture. If another camera has a new image, its evidence is kept and the report identifies the skipped camera. If every image repeats, no observation is added. A scheduled attempt retries within the remaining lecture.

Open **Camera health** and select a row to read its full diagnostics, including any duplicate feed and source checkpoint. This check handles exact frozen frames and exact loops. Compression changes and near-duplicates can pass it. It does not establish liveness or prevent all replays.

### Low scene change

The app also compares each usable live camera view with up to eight recent views from that camera. This separate check warns when the center of the scene barely changes, even if a clock updates or JPEG compression changes. It keeps up to eight 96 × 56 grayscale samples per camera in lecture memory (42 KiB of pixel data). It saves no additional images. The existing report and history store the warning and earlier checkpoint number.

Open **Camera health → Low change**, select a row and choose **View evidence**. Use **Compare with checkpoint** and **Return to checkpoint** to switch between the same camera views. The comparison is available while both views have readable evidence. The compact DOCX summarizes warnings and the text report lists the pairs.

A quiet classroom can trigger this warning. Motion in the top or bottom tenth of the frame is ignored. Lighting shifts, different framing or compression may hide a repeat. The app retains the observation and applies the usual attendance rules. Exact duplicates still follow the separate skip rule above.

### Finding a student in a saved report

The Word roster includes a **Photo / face** column. A link such as **2 / 3** opens photo 2 and points you to the number 3 drawn on that image. **Browse** starts at the first photo if there is no candidate. Use **Back to roster** from any photo page. The numbers also work as printed references. The plain text roster lists the same references.

The faculty DOCX lists the full roster once and includes at most three photos. With more than three views, the app starts with the most distinct matched students, then checks whether a different pair of additional photos would cover more students. Only the remaining two slots are optimized. The first overview stays fixed. A third photo is included when it adds matches or review candidates. Each heading shows the number of distinct roster matches. Unknown faces cannot increase that count.

All checkpoints still contribute to attendance. **In app** indicates a candidate outside the selected photos. The Timeline can retrieve omitted views from protected local storage for the same 15-day period. Keep the original report available for the included photos. Existing reports keep their original photo order.

For linked students the app selects one example from the included photos, prioritizing counted observations and then unflagged views. An unresolved candidate still needs human review. Opening a link never changes the recorded result. Similarity scores remain in the local technical CSV.

### Reviewing a saved lecture

Open Lecture analysis, search the Overview by roll, division or name and choose **View evidence**. Timeline opens the first view with a candidate for that student. Use **Next match** and **Previous match** to move through candidates, or select any row to check it yourself. Zoom with the wheel or buttons and drag to pan. The caption distinguishes report photos from locally stored evidence.

Overview keeps your search and selection until you switch lectures or close the window. Leaving Timeline clears the preview. A missing candidate still requires manual review.

### Moving between lectures and unresolved cases

**Switch lecture** in Lecture analysis opens a searchable list of 12 results at a time. Filter by attendance status or enter a report reference, date, subject or time. Select a lecture and choose **Open lecture**. A single result is preselected. Esc closes the list without changing lectures. Opening a different lecture resets the old search and photos and starts on Overview.

In Timeline, **Next to check** cycles through students marked Review or Not detected. The case number shows the current position in that group. **Previous match** and **Next match** move between photos of the same candidate. These controls only navigate the saved evidence. They do not change attendance or mark a case resolved.

### Resume an evidence review

Select a student and camera row in Timeline and choose **Save place**. One bookmark per lecture is shared by users of the same local Windows profile. Saving again replaces the previous place. The stored bookmark contains only the protected student identifier and view position. It creates no extra photo and changes no attendance decision.

Filter Lectures or Switch lecture by **Saved place**. Open the lecture and choose **Resume review** to return to that exact view. The app opens Overview first to avoid showing a photo automatically. Use **Clear saved place** on the bookmarked view to remove it. Bookmarks expire with their lecture evidence after 15 days.

### Compare camera angles

In Timeline, choose **Other camera** to check the same student at the same checkpoint from another angle. This works even when the student has no match in that photo. The control is hidden for single-camera lectures and disabled at checkpoints without another readable camera record.

Candidate views count images. Checkpoints count distinct capture times with a candidate. Two angles at the same checkpoint can contribute two candidate views but only one checkpoint. These counts help locate evidence and do not change the attendance decision.

In Overview, narrowing or widening a search keeps the selected student if they still match. When the student drops out of the results, select a visible student before opening evidence.

### Day 3 recognition and evidence checks

- **Candidate ranking.** The recognition policy needs only the best two students. For finite scores, ClassSense finds them directly and preserves the original order for ties. This changes ranking work only. The neural network and thresholds are unchanged.
- **Report photos.** For lectures with more than three views, new student coverage still takes priority. Ties favor fewer presentation flags and camera warnings, then higher estimated stability and image detail. The report still includes at most three photos.
- **Coverage.** Each camera has its own grid. A red cell means fewer than half of detected faces passed quality checks at three or more checkpoints and at a majority of checkpoints with detections in that cell. This is a prompt to inspect the camera. Empty seats and completely invisible areas cannot be distinguished from these measurements.
- **Review.** Related faces and Timeline explain the stored decision. A close pair of candidates, a duplicate identity in one view and a below-threshold match have different explanations. A missing detection cannot establish absence.
- **Long lectures.** Successful live checkpoints release their JPEGs from memory after the protected recovery transaction commits. The report keeps its selected images available for immediate review. Other photos are loaded on demand from protected local history. Uncommitted photos stay in memory for export. Detection metadata and eligible samples still grow with the lecture.

### Day 3 model diagnostics and draft review

**Live capture** offers **Report preview** after starting a lecture. Wait for the first checkpoint. This read-only snapshot shows totals first. On a private display, choose **Show roster**, select a student and choose **View evidence**. **All photos** in this preview follows the same selection and order as the compact export. The preview shows content, not Word pagination. Closing it leaves capture running. Scheduled captures can change the final report. Ending the lecture still saves and sends according to existing settings.

**Lecture analysis → Model** groups measured processing times by camera and Fast or Balanced mode. Detection includes any wait for the inference lock. Preparation includes quality checks, alignment and primary embedding. Total covers processing through JPEG encoding. The peak is the slowest image. Older and simulated lectures may have no timings.

The checkpoint summary counts students with zero, one or multiple counted checkpoints. **Current gallery** compares approved samples for this roster with permanent references currently loaded. The advisory drift check uses a fixed 0.50 cosine threshold independent of attendance settings. It cannot establish a change in identity or accuracy. **Coverage** suggests framing adjustments from recurring quality problems in image coordinates. Check the opposite edge after moving a camera.

On a dynamic ArcFace model, Light mode processes up to two faces in one batch. Standard mode uses four, increasing to six on machines assigned eight inference threads. Fixed single-image models remain at one.

Run **Benchmark Light.cmd** locally to measure CPU performance with at most two inference threads and one OpenBLAS thread. It uses a temporary register, synthetic vectors for 90–200 students and a bundled image tiled twelve times. The class sizes measure ranking only. The repeated face tests processing load, not recognition of different people. Compare medians on the same computer under similar load.

### Day 4 evaluation and review

In Settings, choose **Estimate match threshold from labelled CSV**. Supply label and score columns with genuine and impostor pairs. Use the slider to compare false matches and missed matches. Reset returns to the highest cutoff tied for the lowest balanced error across the 0.01 to 0.99 grid. **Use in settings** changes the form only. Save separately. Keep calibration trials separate from evaluation trials.

In Lecture analysis, **Compare** scores the original and adaptive proposals against an independently completed roll call. Precision divides correct present marks by all proposed present marks. Recall divides correct present marks by actual present students. N/A means the denominator is zero. Review cases remain pending.

**Trends** shows up to eight lectures ending at the selected lecture with the same subject, semester label and exact roster IDs. It displays proposed results. Changes in section membership start a different comparison group.

**Camera health** counts images in which multiple faces suggest the same student. The same student in two different camera views does not trigger this warning. Presentation flags are separate and require manual review. Older reports may lack duplicate counts.

**Model** shows whether Light mode is active and compares recorded processing time per checkpoint with the capture interval. Two or more checkpoints using at least half the interval prompt a recommendation to try Fast mode or a longer interval. No timing recommendation changes settings automatically.

### Day 4 offline experiments

Close other heavy applications and run **Run Experiments.cmd** in the app folder. It uses the local model files, a temporary empty register and Light mode. Open the newest folder under `experiments`. Each run gets a new directory. Open `report.html` locally to see the confusion matrices and F1 plots. The CSVs contain per-trial results, pooled results and image stress checks. `conditions.json` records seeds, thresholds, dependencies and model fingerprints. Outputs contain aggregate measurements only. The app does not email these files. Delete a run folder to discard the results.

**Decision simulation.** Twelve deterministic trials (seeds 401–412) each have 80 scripted present and 20 absent students. Each gets five synthetic 512-dimensional references. Probes and one simulated recent reference share a shifted identity vector. This construction favors adaptive matching. The clean condition assumes correct approval. The wrong-update condition rotates 20 recent samples among different identities in each trial. Neither tests the human approval process. Each checkpoint samples present students independently with probability 0.82 and adds an unrelated visitor and a visitor similar to the same absent student. The repeated visitor deliberately tests whether the attendance rule can amplify a false match.

The runner uses the app's candidate ranking, decision thresholds and lecture rules. It compares the first checkpoint with all six on identical observations. Without updates, adaptive-only observations do not count toward presence. Review remains separate from Not detected. F1 treats present students in either group as missed automatic marks. Pooled counts represent 1,200 paired student sessions per configuration. These are synthetic scenarios with no claim of measured classroom accuracy.

**Image stress check.** The scikit-image astronaut fixture supplies the reference and all probes. Fast processes the whole image. Balanced also processes a fixed crop starting 15% from the left at the top and spanning 65% of the width and height. The runner applies brightness multipliers of 0.35 and 1.6, Gaussian blur with sigma 4, and a grey rectangle over the lower face. It records the detector count, embedded faces, named candidate score, decision and single-run processing time. These probes measure sensitivity to transformations of one source. They cannot measure generalization to different people. No test images are exported.

For independently labelled lectures, use **Compare**. After scoring the roll-call CSV, the app shows F1 alongside false marks, missed or pending cases and review counts. Keep calibration and evaluation files separate.

### Day 4 repeat checks and research dashboard

Open **Lectures → Research** and choose **Run experiments** with live capture stopped. The trial runs in a separate process. Closing the panel leaves it running. Reopen Research to check progress or inspect the latest compatible results. Select **Results folder** for the HTML report and CSVs.

Each of the twelve decision rows uses the same 960 scripted present and 240 scripted absent cases. The standard rule accepts one strong match or two qualifying checkpoints. The optional separated rule requires a strong match plus a qualifying observation at a different checkpoint at least 60 seconds away. Multiple cameras at one point cannot meet the time requirement. A missing time cannot establish separation. Enable this option in recognition settings before starting a live lecture. The choice is saved in recovery drafts and reports. Photo uploads retain the standard rule.

**Masked retry** is a separate experimental setting, off by default. For a unique candidate still in Review, it hides the lower 40% of the aligned crop and tests that crop and its mirror. Both must independently meet the usual match and margin rules for the same identity. A successful retry can only produce a probable observation. Nothing is retried for unknown, conflicting or ambiguous identities. Camera health reports attempted and supported retries. The score column formerly called before_mirror is now before_retry.

The image experiment compares Fast, Balanced and Balanced with masked retry on 11 conditions. These include high coverage and patterned obstructions. A retry cannot recover an undetected face. The high-cover case remained in Review on the bundled fixture. No general improvement in occlusion accuracy has been demonstrated.

### Day 4 paired confirmation and returning visitors

Under **Settings → Live lecture confirmation**, Standard keeps the original rule. Paired requires two qualifying checkpoints separated by at least 60 seconds, even for a strong match. Separated also requires one strong match. Multiple cameras at a single checkpoint contribute once. Missing timing cannot establish a pair. A lecture with just one qualifying checkpoint goes to Review under either timed rule. Existing strict settings retain Separated. Single-image uploads still use Standard.

In the final roster or a saved lecture overview, choose **Present (1–2 hits)** to inspect Present proposals supported by only one or two counted checkpoints. In saved Overview, **Update changed** lists proposals that differ from their originals-only baseline. These filters leave the saved results intact.

**Research → Returning visitors** shows 24 new seeded trials (901–924) with 1,920 scripted present sessions and 480 absent sessions per row. The same lookalike appears in the first one, two or six checkpoints with varying similarity. The roster, gallery and other probes are identical across conditions within each seed. See validation.csv for pooled counts and validation_trials.csv for the individual runs. Counts across rows overlap. These trials test a specific failure mode. A returning lookalike can satisfy Paired. Teachers should check questionable evidence against the roster before ERP entry.

### Day 4 semester check

Under **Settings → Recognition**, **Check matches against other students in this semester** is off by default. Enable it only when the college permits comparison with permanent references for students outside the lecture roster. It checks qualifying candidates locally against other current-semester permanent references. It never assigns attendance to someone outside the roster. An outside score must reach the configured match threshold and equal or exceed the original roster score. A conflicting face is excluded from automatic counts and appearance updates. Other valid observations can still support the same student.

Use **Roster conflict** in the result window to inspect affected roster candidates. Camera health shows excluded observations. The DOCX and TXT summary count affected observations, not unique students. The app does not add outside names or comparison scores to the reports. Classroom images may still show visitors. The extra comparison uses batches of up to 256 faces and 256 outside identities and adds CPU work.

**Lectures → Research → Semester check** compares matching against just the roster with three outside-reference conditions. Each row reuses 40 rosters (seeds 1801–1840), 3,200 scripted present and 800 absent cases. Four synthetic visitors per roster resemble four absent students, while four additional enrolled lookalikes resemble students who are present. Each visitor has a distinct identity vector correlated with the target. Visitors appear at all six checkpoints. The test uses Paired and permanent references only. The unregistered condition still compares with the four non-visiting lookalikes. The earlier Returning visitors test uses the target's own underlying identity and remains a separate worst-case scenario.

Open visitors.csv for totals or visitor_trials.csv for individual trials. Enrolled visitors have synthetic references derived from their own identity vectors, which favors this check. Unknown visitors have no such protection. Do not interpret this test as a classroom accuracy estimate or evidence of misconduct.

### Day 4 · Checking permanent photos

Open **Register tools → Quality → Check reference photos**. The scan compares saved embeddings in the active register. A photo is flagged when fewer than half the other permanent views reach the configured match threshold against it. Numbers start at 1 in enrollment order. Review unusual poses and lighting before deciding whether to re-enroll. Recent counts approved updates lacking majority support. The scan changes no records.

**Settings → Recognition → Check support across permanent photos** is experimental and off by default. For profiles with three or more permanent views, two normally support a candidate at the match threshold (review threshold for adaptive matches). A direct probable match with no flagged references can also pass if three views reach the match cutoff minus the smaller of the margin and 0.05, never below review, and the best and third scores differ by at most 0.10. This exception excludes image retries. If photos disagree, the required aggregate score also rises by one configured margin per flagged photo, up to two margins and capped at the strong threshold. With defaults, one flagged photo raises 0.50 to 0.55. A held observation counts only as review evidence. Later independent matches can still confirm attendance. New appearance suggestions require a majority of permanent photos to support both observations, with another check at approval. Existing approved updates remain stored.

This heuristic can defer genuine matches under poor lighting. A deliberately inconsistent profile in a regression test demonstrates one failure mode. It gives no estimate of classroom accuracy or general unknown-person rejection.

Select a row in **Research** to see correct confirmations among scripted present cases, false marks among absent cases and the total pending review. **Benchmark Light.cmd** includes a separate comparison against 5,000 outside profiles with 67 planted conflicts in 200 probes.

### Days 5–7 · Register, roster and camera controls

- Search Students or the lecture roster with **=001** for an exact roll, including leading zeros. Add a name fragment or choose a division to separate repeated rolls. The directory count shows pending registrations among visible rows. When a photo is very similar to an earlier one (cosine score at least 0.985), enrollment suggests another angle. This is advisory. The existing duplicate cutoff of 0.9999 still blocks the photo.
- **Add visible** keeps earlier selections. **Use only visible** replaces the selection with the current search and division results. Check the totals by division, then save. Reset selection restores the previously available saved students before saving. A pending registration needs photos before it appears in a lecture.
- Preview makes no attendance decisions. With the view hidden, the board shows full, partial or missing camera coverage. A manual capture during a total outage records no checkpoint and leaves the next scheduled capture unchanged.
- **Fewest false matches** in the labelled CSV threshold tool selects the permitted cutoff with the fewest observed false accepts, breaking ties by missed genuine matches and then the higher cutoff. Check the miss count before applying. Saving the settings remains a separate action.
- Run experiments again to see **Research → Photos**. Each pair compares the same synthetic rosters with photo support off and on. Mixed replaces one of five references in four present and four absent profiles per roster. The test uses paired captures without semester comparisons. The image trial records masked embedding counts. An unsuccessful first masked view now skips its mirror, since both views must agree.

### Day 8 · Checking a disputed mark

From a saved lecture, open **Overview**, enter **=001 @A** and press Enter. This means exact roll 001 in division A. Pressing Enter opens the evidence only when one visible student matches. For a shared roll, add the division or select a row and choose **View evidence**. The same search works after **Show roster** in current results. Ordinary name fragments work for older records without structured rolls. Exact filters use the saved label, so later register transfers do not change the lookup. For identifiers containing spaces, use plain search and verify the full row.

Compare the checkpoint, camera and numbered face with the highlighted area. Use **Other camera** for the same checkpoint or **Next match** for another candidate. The highlight is a suggestion for a teacher to check. Missing evidence cannot establish absence. After the 15-day period, the timeline explains why individual evidence is unavailable. Consult the faculty copy if retained and record any correction in the college ERP.

### Days 5–8 · Search and camera updates

Use **=001 @A** to find roll 001 in division A in the import preview, directory, lecture roster and evidence review. Add words to narrow the results. In the import preview, search spans all pages of the selected filter. **Clear** restores the list. Import still adds every new row in the file, and any unresolved error blocks the whole import.

The roster editor shows additions and removals since opening. Unavailable students appear separately. Check the counts before saving, especially after **Use only visible**.

During partial outages the camera strip lists the offline camera numbers. A skipped manual capture leaves the schedule unchanged. A new camera frame clears the waiting message if no other warning has replaced it. Duplicate-image checks still run before a checkpoint can count.

### Day 8 · Reviewing several students

In the current lecture results, **Weak support** appears when the optional photo check has held at least one observation. It includes students who later qualified at another checkpoint. Use **Next to check** inside the photo viewer to move between unresolved students in the current filter. It wraps at the end, starts each student on their related faces and makes no changes to the proposal. Choose **All photos** for manual inspection when there are no related faces.

**Benchmark Light.cmd** now measures temporary enrollment allocations for five probes and 5,200 synthetic identities. These allocations exclude the stored gallery, model and camera buffers. Enrollment compares up to 256 identities at a time and keeps track of which profile owns the closest individual photo during the same pass.

### Day 9 · Choosing a subject by keyboard

In Live capture, use Tab or Shift+Tab to reach the subject button, then press Space or Enter. Type words from the subject in any order. For example, “division distributed” finds both divisions of Advanced Distributed Systems. Use the arrow keys and read the full name beneath the list before pressing Enter. Escape keeps your previous choice. The compact button preserves the end of a long name so you can check the division.

In Switch lecture, type a search, press Down to enter the results and check the full subject below the list. Enter opens the selected lecture.

### Day 9 · Reviewing the current lecture

Choose **Show roster** to begin. Ctrl+F selects the search text. Use Alt+Up or Alt+Down to cycle status filters. Down moves from search to the matching rows. Select a row with the arrows and press Enter to see evidence. When two divisions share a roll number, type a division too, for example `=001 @A`.

In the viewer, press A to switch between related faces and all photos. Left and Right move through the photos. N advances to the next unresolved student in the filtered list and wraps at the end. Backspace returns to the selected row. Esc hides names and photos. These controls do not change attendance.

### Day 9 · Reviewing a saved lecture

In Overview, Ctrl+F selects the search text. Use Alt+Up or Alt+Down from the search field or roster to switch status filters. Press Down to enter the results and Enter to open the selected student's timeline.

With the checkpoint list focused, Left and Right jump between matches, A switches cameras at the same checkpoint when available, and N moves through unresolved cases in the whole lecture. The student selector keeps its normal typing behavior.

Use Backspace or **Back to roster** to return to Overview. Your filters stay in place. If the current student falls outside the results, the previous visible selection remains. Ctrl+F returns directly to search.

### Day 9 · Editing the lecture roster

Search by name or use `=001 @B` for roll 001 in division B. Ctrl+F selects the search text. Alt+Up and Alt+Down cycle divisions from the search box or list. Press Down to enter the list and Space to change the focused student's inclusion.

**Add visible** and **Clear visible** affect the rows shown. **Use only visible** replaces the selection and asks before dropping selected students outside the results. **Reset selection** restores the available students from the saved roster. Use Undo and Redo for up to 100 edits in the open dialog, including bulk changes and resets. Ctrl+Z and Ctrl+Y work with the list focused. Escape discards pending edits. Only **Save roster** writes the selection.

### Day 9 · Selecting and transferring students

On Students, Ctrl+F selects the search text. In search or the list, Alt+Up and Alt+Down cycle divisions. Alt+Left and Alt+Right cycle enrollment status. Changing a filter clears the selection. Press Down from search to focus the list. Use Ctrl+Up or Ctrl+Down to move without changing the selection and Space to toggle a row. Ctrl+A in the list selects visible registered students.

Press Enter to edit one selected profile or transfer multiple selected students. Escape cancels a profile edit. The transfer preview counts students who will actually move and reports duplicate rolls before confirmation. Rolls keep leading zeros. Review affected lecture rosters after a transfer.

### Day 9 · Previewing Excel and CSV imports

Import adds every new student in the reviewed file. Search, status filters and pages only change the preview. If new students are outside the current page, check the count in the confirmation. Choose No to keep reviewing. A page without new students cannot start an import. Any row marked **To fix** blocks the whole file.

Use Ctrl+F to search, Alt+Left or Alt+Right to change status filters, Down to enter the results and Ctrl+Page Up or Ctrl+Page Down to change pages. Escape clears a search first.

If you edit the register after opening it, use **Recheck file**. ClassSense reads the student rows again before saving. If they differ, the import stops so you can review the revised file. Existing photos and profiles stay in place.

### Day 9 · Finding pending students during enrollment

Press Ctrl+F to search pending students. Type `=001 @B` for roll 001 in division B. One match fills the profile automatically. With multiple matches, choose a name or use Up and Down. **Next pending** cycles through the current results. Check the name, roll and division before starting capture. If there are no matches or no student has been chosen from several results, photo collection is disabled.

Escape in the search box clears an unlocked search. Outside a queue this returns to individual registration. In a queue, choose a queued student to continue. Saving a queued enrollment keeps the search active. When the last matching student is saved, clear the search to continue with the rest of the queue.

### Day 9 · Locating saved reports

In Reports, use Ctrl+F to search by words in any order or enter a modification date as YYYY-MM-DD. Combine dates with DOCX, CSV or TXT. From search or the report list, Alt+Left and Alt+Right change dates, and Alt+Up and Alt+Down change file types. The date is when the export was last modified, which can differ from the lecture date.

Enter in search opens a single match. With several matches, use Down and check the full filename below the list before pressing Enter. Refresh or F5 rescans the folder and preserves filters. Clear resets all filters.

**Delete all exports** is available only on the unfiltered list. A change to the export list while confirming cancels the bulk action. Deletion is permanent and leaves lecture history intact. Word lock files, folders and symbolic links are excluded.

### Day 9 · Reviewing expired evidence

Open Retention to check the 15-day cutoff and six counts. Documents and scores are files. Stored photos, camera views with face details, saved review positions and interrupted lectures are database entries. The size estimate covers files only. An interrupted lecture includes its saved checkpoints.

Refresh checks again. **Remove expired evidence** is available even when only database entries are due. Confirmation uses the displayed cutoff. If the set of expired records or file details changes before confirmation, review the new counts. Close open documents and retry any files that could not be removed.

Automatic checks still run at startup and daily while running. Text summaries, attendance history, semester registers and copies already sent by email remain. Deleted profiles and register backups follow the separate seven-day schedule.

### Day 9 · Editing settings on a classroom display

Use Alt+Left or Alt+Right to switch sections and Ctrl+S to save. Switching sections keeps your edits. Before leaving Settings or closing the app, a prompt lists the changed sections. Choose Yes to save, No to discard or Cancel to continue editing. Cancel is the default. Camera addresses and passwords do not appear in this prompt.

For a new subject, select **Add subject** before saving. Save checks all sections together. If validation fails, the form opens the section that needs attention. Review faculty email addresses before enabling delivery.

### Day 10 · Finding a lecture and checking a numbered face

On Lectures, Ctrl+F focuses search. Combine subject, time or a reference such as `#123456`. Enter opens a unique match. With several results it focuses the first card. Move with Up and Down, then press Enter or Space. Alt+Up and Alt+Down change the status filter from search. Ctrl+Page Up and Ctrl+Page Down move between pages.

In the roster, enter `=077 @B` and press Enter. The timeline centers a single candidate and shows nearby seats. **Fit** restores the full image. **Locate** centers the candidate again. Multiple candidates stay in context. A highlighted box helps locate evidence and does not confirm attendance.

In interrupted lectures, search by subject, start time or draft reference. Down or Enter selects a row for review. Check the times and camera count before choosing **Check draft** or **Save report**. Recovery creates a local report without sending email.

## Day 11 · Fixture manifest and deletion checklist

Run `Run Experiments.cmd --check` on Windows. Each successful run writes a snapshot of the
experiment inputs to `experiments/trial-*/conditions.json`. The runner verifies the bundled
image checksum before inference. If it differs, check the installed scikit-image package and
review the source before changing the pinned value. Never substitute a student image.

| Source | Intended use | Expected data |
|---|---|---|
| Generated NumPy vectors, seeds 401–412 | Main comparison | 12 rosters × 12 comparisons |
| Generated vectors, seeds 901–924 | Returning visitor | 24 rosters × 9 comparisons |
| Generated vectors, seeds 1801–1840 | Distinct visitors | 40 rosters × 4 comparisons |
| Generated vectors, seeds 2101–2140 | Permanent photo support | 40 rosters × 4 comparisons |
| Bundled scikit-image data/astronaut.png | Image sensitivity only | One 512 × 512 source, 11 conditions × 3 modes |

In every synthetic roster S000–S079 are present and S080–S099 are absent. Visitors are outside
the roster. Each scenario reuses the same seed across paired conditions. Count each roster once
per condition. The runner checks each trial for 80 present and 20 absent outcomes before writing
a report. The image reference and transformed probes share a source. Exclude them from independent
accuracy estimates and calibration. No classroom register, camera or teacher labels are required.

### After each experiment

- [ ] Check the run folder for the HTML report, conditions JSON and nine CSVs. The runner keeps
  synthetic vectors and image derivatives in memory and uses a temporary gallery removed on normal exit.
  It leaves the original package fixture and installed models in place.
- [ ] Keep only the aggregate runs needed to reproduce the submitted results. After assessment,
  delete unneeded trial folders and any separately exported copies. Verify the selected folders are gone.
  Custom output directories and backups need separate checks.
- [ ] For any separately conducted teacher evaluation, keep labeled CSVs private. Check for
  duplicate identifiers and conflicting columns before scoring. Delete working copies when review ends.
- [ ] The 15-day lecture cleanup is separate. Preview expired entries in the app before confirming
  removal. Check exported reports, email attachments and backups separately. For a disposable
  rehearsal run `python scripts/check_retention.py` from the development checkout.

### Checking saved experiment results

The runner stages files in a temporary folder and publishes a trial folder only after all outputs
have been written. To verify a saved run, replace the example folder with the path printed by the runner.

```powershell
.\venv\Scripts\python.exe scripts/experiments.py --verify experiments/trial-YYYYMMDD-HHMMSS-ffffff
```

Verification uses the Python standard library. It checks the nine CSVs, HTML report and recorded
settings in conditions.json. Keep the original eleven files together. Unexpected files or folders
fail verification so you can check for unrelated material before sharing. The verifier leaves
them untouched. Save notes or edited copies outside the run folder.

These checks detect accidental edits. Anyone who can replace both data and checksums can change
the run. Older runs with output checksums alone get an explicit warning about unverified settings.
For older runs without any checksums, rerun the experiment to produce a verifiable copy.

Both Run Experiments and Benchmark Light use a new temporary gallery and the same checked image
fixture. They skip the application configuration that creates classroom directories. A pre-existing
gallery is refused. The regular application continues to open the configured classroom register.

A forced shutdown can leave a .pending- folder. After the runner exits, discard any partial output there.

### Comparing model files with a saved experiment

Use the run folder printed by the experiment runner in place of the example below.

```powershell
.\venv\Scripts\python.exe scripts/experiments.py --verify experiments/trial-YYYYMMDD-HHMMSS-ffffff --check-models
```

This also compares the detector, ArcFace recognizer and optional stability weights with the
saved settings. It reads fixed local paths and runs without inference. For an archive on a PC
without the models, omit `--check-models`. Model comparison requires a run with a settings checksum.

Experiments compare the model files before loading and after inference. If those snapshots differ,
the runner stops before publishing results. Restore missing or damaged files from the intended
installation before repeating the experiment. An absent optional stability model is recorded as
disabled. If it is present but cannot load, the experiment stops to avoid an unintended comparison.

Each new conditions.json includes the Python and ONNX Runtime versions, inference thread count
and Light mode setting. Matching weight files alone cannot establish equivalent hardware,
runtime performance or classroom accuracy.

### Recovering multi-camera lectures

Review drafts verifies every saved image before export. Recovery reads images one at a time and
reloads selected photos for the report. Other protected photos move directly into local history.
If a saved checkpoint changes during recovery, the app cancels the export and keeps the draft.
Reopen the dashboard to review the latest saved version. Expired drafts cannot be exported.
Copies already exported or emailed follow their own retention process.

Run `python scripts/check_recovery.py` for an offline rehearsal using rosters of 90, 100, 150
and 200 students. It checks that every image is still readable after saving and verifies names,
attendance proposals and report photos. It uses a temporary register and sends no mail.

### Timed confirmation across cameras

New live captures preserve fractional elapsed seconds. Paired and Separated compare distinct
checkpoints at least 60 seconds apart. Separated also needs a strong match in the qualifying pair.
Two cameras at one checkpoint contribute at most one sighting per student. Manual captures
use the same time rule. The standard attendance rule is unchanged.

A checkpoint with missing, invalid or conflicting elapsed times can still show sightings for
review. It cannot supply timed confirmation. Other valid checkpoints can still confirm the student.
When the schedule is incomplete or inconsistent, the review cover and reports flag the problem
and omit the unreliable coverage count. The Word report keeps the original photo limit.

Older drafts retain their recorded whole seconds. Fractional timing cannot be reconstructed
from those records. No previously saved attendance proposals are rewritten.
