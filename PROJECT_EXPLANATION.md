# ClassSense | Engineering notes

**Om Bhamare · B.Tech project**

## Project question

Can multiple classroom observations, targeted face detection and reviewed updates to a student's facial references reduce missed students while keeping false presence marks low?

The application proposes a roster for faculty review. Official decisions and corrections take place in the college ERP. The current application has no feedback connection to that ERP.

## What the system does

| Stage | Implementation | Decision |
|---|---|---|
| Registration | SQLite, Excel and CSV | Division and roll identify an active registration. Rolls can repeat in different divisions. |
| Enrollment | InsightFace and OpenCV | Collect five distinct photographs. Check face count, exposure, face width, blur, approximate pose, identity consistency and potential duplicates. |
| Detection | SCRFD with optional overlapping regions | Locate faces and suppress overlapping boxes from the same camera frame. |
| Identification | ArcFace embeddings and NumPy | Rank only the selected roster using the mean of the three most similar original samples. |
| Decision | Observation history | Combine repeated evidence and flag conflicts for a teacher. |
| Reporting | SQLite, python-docx and optional SMTP | Save session history, prepare the faculty documents and keep raw similarity scores local. |

The pretrained ArcFace, detection, anti-spoof and expression networks keep their original weights. A separate stability model learns from degraded examples offline. Teachers can approve individual gallery updates. Guided enrollment uses timed pose prompts and quality checks. It does not certify pose direction or liveness.

## Cameras and capture

Each configured camera has a reader that reconnects after stream failures. A snapshot older than three seconds is excluded. If one camera is unavailable after a short wait, available views can still produce evidence. The report records the missing cameras for successful checkpoints. A complete outage produces no observation.

**Fast** processes the whole frame. **Balanced** also runs four overlapping regions on frames larger than 960 pixels along their longest dimension. Manual per-camera zones override the automatic tiles for that camera. A zone line such as `1,0,0,55,55` covers the upper-left 55 percent of each dimension on the first configured camera. Zone positions are percentages of the original resolution. Balanced mode applies non-maximum suppression at 0.40 overlap.

The current automatic regions use fixed geometry. Camera alignment and placement still need classroom testing. Multiple cameras contribute observations to a shared checkpoint. The system does not reconstruct a 3D position or track students between seats.

## Processing cost and recovery

SCRFD runs on the frame and selected regions. The pipeline maps boxes and landmarks into the full image, suppresses overlaps and tests quality before ArcFace runs. Accepted regions use batches of up to four aligned faces. The match policy receives the two highest-ranked candidates, including the runner-up needed to reject close matches. Changes to one student reload that student's protected references only.

A processed live checkpoint commits its camera views together. The recovery record contains protected JPEG images, roster labels and decisions. Appearance vectors and expression predictions are excluded. The transaction that saves final results also removes the draft. A failed transaction leaves the saved checkpoints available for recovery. The database and exported documents are separate storage systems. A power cut during publication may leave files without a corresponding history entry.

## Provisional recognition policy

Similarity is a cosine score. The defaults need to be evaluated using separate classroom sessions.

| Condition | Treatment |
|---|---|
| Poor-quality face or score below 0.35 | Leave unidentified. |
| Gap between the two best eligible identities below 0.05 | Mark ambiguous, even when both scores are high. |
| Two faces in one image claim the same identity | Mark both as conflicts. |
| Score from 0.35 to below 0.50 | Review unless an approved adaptive sample supplies additional evidence. |
| Score from 0.50 to below 0.65 | Probable observation. |
| Score of at least 0.65 with sufficient separation | Strong observation. |

A student is proposed as present after one strong observation or two supported checkpoints. The same identity seen by two cameras at one checkpoint contributes once. A later blank frame preserves earlier evidence. Unresolved candidates appear as Review. Students without candidate evidence appear as Not detected. Neither result establishes an absence.

This policy measures observed presence. It does not establish that a student stayed for the full lecture or prevent a photograph from being presented to the camera.

## Appearance adaptation

A candidate update must be a strong match supported by original references, meet stricter image quality checks and appear consistently in different checkpoints. The engine rejects nearly redundant samples and rechecks the candidate against the full gallery before presenting it for teacher review.

The teacher compares the original reference and a current crop in the results dialog. Approval stores up to one vector per calendar day, keeping the latest 20 entries. A second approval on the same day replaces that day's update. Reset updates in the student directory removes the adaptive gallery and preserves the five originals.

During identification an approved vector can support a separated review candidate that already matched its protected original references at the review threshold. It cannot independently choose another identity. Supported observations still require a second checkpoint. ERP corrections do not automatically update the gallery.

## Evaluation plan

1. Enroll volunteers using distinct reference photos. Include some unenrolled visitors in the test setting with permission.
2. Collect a separate calibration set and later test sessions. Record the seat row, lighting, room, camera resolution and roster size for each trial. Use an independent roll call.
3. For Settings calibration, supply a CSV with headers `label,score`. Use genuine for a verified correct candidate and impostor for a verified wrong candidate. The estimator chooses the match threshold on a 0.01 grid minimizing the average of the false rejection and false acceptance rates. Review the strong threshold and separation margin separately.
4. Compare Fast and Balanced on the same images. Compare single and repeated checkpoints, then compare protected references alone with reviewed adaptation. Keep test sessions separate from tuning data and use updates only from earlier dates.
5. Use `scripts/evaluate.py` to compute presence precision, recall, false marks, review rate and the count of students missed or awaiting review. Also measure latency from camera acquisition through inference and report generation on the actual Windows board.
6. Record failure cases, including occlusion, similar-looking students, poor lighting, visitors and camera dropouts. A roster-level evaluation cannot measure every individual face detection. Use separately labeled face boxes to evaluate detector recall.

## Verification scope

Automated tests cover synthetic recognition decisions, roster selection, registration, duplicate rejection, update rollback, multi-camera observation counts, evidence retention and report consistency. A synthetic stress check exercised 200 roster entries and 12 views over six checkpoints. It used generated vectors and blank test images. Real recognition accuracy, physical camera reliability, email delivery and the effectiveness of adaptation remain open evaluation questions.

## ArcFace stability and selective retries

The stability model is a small neural regressor with nine inputs, two hidden ReLU layers of 16 and 8 units, and one output. It takes the raw ArcFace embedding norm, exposure, contrast, clipping and image detail measurements. It estimates the cosine similarity between an observed embedding and the embedding of a clean version of the same image. There is no clean counterpart available at runtime. This experimental estimate informs camera diagnostics only. It is neither an identity probability nor an attendance rule.

Offline training uses deterministic synthetic degradation after face alignment. The demo split used five portraits of one person for fitting and five portraits of a different person for evaluation. Each portrait supplied 20 views including the original, with variations in resolution, blur, brightness, noise and JPEG quality. Mean absolute prediction error was 0.1004 on the second identity compared with 0.1648 for a constant training median. The data are too small to estimate performance on new classrooms. No student profiles or photo files are stored in the learned parameters.

The optional mirror retry applies to isolated candidates in the original review band. The same candidate must independently pass the match threshold and separation margin using both a mirrored embedding and the normalized sum of the original and mirrored unit embeddings. The result is capped at probable and requires another supported checkpoint. Existing strong or probable matches, ambiguous results, conflicts and unknowns bypass the retry. Technical CSV files preserve the previous score when the retry succeeds. The Compare view holds the mirror setting fixed while comparing adaptive support.

### Development experiment

The experiment excluded the query portrait and its derivatives from the gallery. Each identity had five portraits. The query therefore had four same-identity references and five other-identity references. One group image was skipped. These results use aligned crops, skip the live quality gate and count correct candidates meeting the 0.50 cutoff and 0.05 margin. The benchmark was used in choosing the retry strategy. It is an exploratory comparison.

| Condition | Views | Original | Mirror all | Selective retry |
|---|---:|---:|---:|---:|
| Clean | 10 | 10 | 10 | 10 |
| Reduced resolution | 50 | 9 | 8 | 9 |
| Blur | 40 | 11 | 11 | 11 |
| Exposure | 40 | 36 | 36 | 36 |
| Noise | 30 | 15 | 17 | 16 |
| JPEG | 30 | 6 | 8 | 8 |
| Total | 200 | 87 | 90 | 90 |

These are correlated views of ten source photographs. No unenrolled probes were included. The experiment does not establish a classroom false-positive rate. Validate on separate people, sessions, lighting and cameras before enabling retries for routine attendance.
