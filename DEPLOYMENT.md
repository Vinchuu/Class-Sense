# ClassSense for Windows x64

This is an unsigned academic prototype. Run ClassSense-Setup.exe on a Windows x64 PC with .NET Framework 4.8 and at least 2 GB of free space. It installs for the current Windows account under %LOCALAPPDATA%\ClassSense. Installation runs locally and can take several minutes. Start ClassSense from the Start menu or use Launch ClassSense.cmd in that folder to see any diagnostic output.

Setup refuses to overwrite an existing installation. The new installation starts with no student data, settings, lecture history or mail credentials. Use one dedicated Windows account for protected records. There is no application login. The app keeps its data folder and settings.json inside its installation folder. Never delete that folder to upgrade. To retire the app, close it, preserve required records according to college policy, then remove its installation folder and Start menu shortcut when authorized. This release has no automatic upgrade or migration.

## Verify on the target computer

Open PowerShell in the installation folder. These checks use temporary records and a sample photo. They do not access a physical camera or send email.

~~~powershell
.\runtime\python.exe -E -s -B -X utf8 scripts\smoke_gui.py
.\runtime\python.exe -E -s -B -X utf8 scripts\benchmark.py
~~~

Test cameras, class sizes and network conditions separately. Keep email disabled until the recipient and evidence-sharing process are approved. Check the desktop scaling and camera resolution on the actual smartboard.

## Analysis

Open Dashboard → Lecture analysis and select a saved lecture. The overview filters the roster by status or text. Coverage divides each camera image into 12 regions and counts usable face detections against total detections. A usable detection passed size and blur checks and may still have no identity. Empty regions require a physical camera inspection.

Compare recomputes the original-only result by removing adaptive support from matching decisions. This works because approved vectors can only promote an existing review candidate. Use Export roll call, fill actual with Present or Absent using an independent roster check, preserve identifiers as text, then score the CSV. The app compares the two stored predictions on identical rows. Match accuracy cannot be established without labels. Both Review and Not detected count as unresolved for a student who was actually present.

Timeline shows camera observations against each student. The images come from the original DOCX. Removing or changing that file can remove or invalidate evidence. Individual timeline links and face boxes are protected by Windows DPAPI and expire with the 15-day evidence window. Aggregate camera statistics and proposed results persist. Older lectures have only the data that was originally recorded.

Camera health shows estimated frame rate, retries, average brightness and detail for successful captures. A camera missing at a partially successful checkpoint is listed under diagnostics. A total outage produces no evidence. Warnings are provisional and need calibration for each room.

## Presentation checks

Live recognition applies the Open Model Zoo anti-spoof-mn3 model to usable face crops of at least 80 pixels per side. The score for class 1 at or above 0.85 prompts teacher review. Flagged samples are excluded from appearance updates. The flag does not change attendance. Uploaded photos bypass this check. A low score does not prove liveness. Run controlled trials with volunteers, paper prints and screens at different distances and measure both missed attacks and false alarms. Raw scores stay in the local technical CSV.

Model sources and usage terms should be reviewed before distribution or college rollout. This package is intended for local academic evaluation.

- InsightFace buffalo_l — https://github.com/deepinsight/insightface/tree/master/model_zoo
- MobileFaceNet expressions — https://github.com/opencv/opencv_zoo/tree/main/models/facial_expression_recognition
- Anti-spoof MN3 — https://github.com/openvinotoolkit/open_model_zoo/tree/master/models/public/anti-spoof-mn3
- Python and package license files are under runtime. The two additional classifier licenses are in their model directories.

## Recognition experiments

The bundled stability predictor estimates degradation using ArcFace and a trained neural regressor. It provides camera diagnostics only. Optional mirror retries are disabled by default. Enable them in Settings for controlled tests and view the counts in Lecture analysis → Camera health. See PROJECT_EXPLANATION.md for sample sizes and limitations.

## On the classroom display

Use Preview cameras and Check framing before starting. Framing runs the face detector and size, landmark and focus checks. It never compares students against the roster. Counts are face views across cameras. Check seats with no boxes as well as amber boxes. Preview images are temporary. Hide view during the lecture keeps capture active. Checkpoints display times and camera counts. The final list is hidden until Show roster. This is a display control and provides no access restriction.
