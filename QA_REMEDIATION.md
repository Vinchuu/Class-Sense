# ClassSense Windows QA fixes

This review covers the desktop code after 88310a5. I used temporary registers and scripted camera feeds. I did not open a college register for migration, change attendance policy, send mail or upload student data.

**28 fixed and 8 partially fixed** including the appendix. All four corrected P1 findings are fixed. The original 35 account for 28 fixed and 7 partially fixed.

## How to read the results

The original table has 35 IDs. Its appendix moves BUG-002 from P1 to P3 and adds BUG-036. The updated total in the appendix missed one P3.

| Scope | P0 | P1 | P2 | P3 | P4 | Total |
|---|---:|---:|---:|---:|---:|---:|
| Original table | 0 | 5 | 18 | 11 | 1 | 35 |
| Same IDs after correcting BUG-002 | 0 | 4 | 18 | 12 | 1 | 35 |
| Including BUG-036 | 0 | 4 | 19 | 12 | 1 | 36 |

Fixed means the corrected behavior was checked locally. A row can include an inaccurate subclaim alongside a verified defect. Partially Fixed means some work or verification remains. Paths below are relative to `src/` unless they start with `/`, which denotes the repository root.

## Security, crashes and data integrity

| ID | Verified behavior and change | Files | Verification | Status |
|---|---|---|---|---|
| BUG-001 P1 | Startup trusted a pickle. Removed deserialization. Save finite 512-component embeddings as Windows-protected JSON in a separate, atomically replaced vector file. Original pickle files stay untouched. | core/database.py, /.gitignore | Blocked pickle loading in the test, compared original bytes and round-tripped a protected vector. | Fixed |
| BUG-003 P1 | Unsafe term characters reached Windows paths. Validate subject and term before export, including device names, trailing dots, control characters and UTF-16 length. | core/inputs.py, report_generator.py | Rejected invalid names. A malformed term left the output directory empty. Normal DOCX exports passed. | Fixed |
| BUG-004 P1 | A released checkpoint could reopen SQLite during finalization. No deadlock was reproduced. Read the draft photo through the active transaction and reject missing rows. | core/history.py | Counted one connection while saving a released photo. Checked recovered bytes and recovery at four roster sizes. | Fixed |
| BUG-005 P1 | Sender and recipient checks were inconsistent. Reject invalid addresses before connection, honor the enable switch, use EmailMessage attachments and close SMTP on failure. Added a connection-only test in Settings. | email_automation.py, core/inputs.py, tabs/settings_tab.py, ui.py | Mock SMTP saw no call for blank or malformed addresses. A spaced filename survived and a failed login exited the context. Live delivery remains untested. | Fixed |
| BUG-006 P2 | Gallery refresh and audit iteration lacked a common lock. Guard reads and writes with a reentrant lock and give the audit consistent copies. | face_recognition_module.py, tabs/register_tools.py | Four workers ran 1,000 mixed refresh and snapshot tasks. All three sets of keys agreed. Recognition smoke test passed. | Fixed |
| BUG-007 P2 | Untrusted labels reached CSV and embedded Word parts had no size limits. Escape formula-like labels, bound reads, reject document types and limit picture decoding. | core/inputs.py, report_generator.py, tabs/insights.py | Formula prefixes escaped, ordinary roll preserved, DTD rejected. Normal embedded evidence opened in saved review. | Fixed |
| BUG-008 P2 | Invalid camera settings could escape the enrollment callback. Validate source type and show parse errors in the hint. | core/cameras.py, tabs/enrollment_tab.py | Injected a parser failure and checked the hint. Simulated enrollment camera lifecycle passed. | Fixed |
| BUG-009 P2 | Upload paths decoded arbitrary sizes. Check JPEG, PNG or BMP format, 20 MiB and 40 megapixels before conversion. Apply EXIF orientation. | core/inputs.py, tabs/enrollment_tab.py, tabs/live_capture_tab.py, emotion_overlay.py | Reduced both limits independently to exercise refusal. Valid PNG, partial enrollment, undo and expression tests passed. | Fixed |
| BUG-010 P2 | Saved trials displayed without checking their manifest. Verify first, clear stale results on failure and identify legacy runs with incomplete verification. | tabs/experiment_panel.py, /scripts/check_saved_review.py | Tampered HTML disabled review. A fresh run verified nine CSVs, HTML and model settings. Hashes detect changes relative to a trusted manifest. | Fixed |
| BUG-011 P2 | Monthly reports selected the alphabetically greatest label. Select the latest observation by date, start, recording time and ID. Historical timestamps have no zone information, so retention still uses local dates. | core/history.py | A newer label sorted before the old label and won. The 1,000-row export passed. No historical UTC conversion. | Partially Fixed |
| BUG-012 P2 | Subject entry stripped meaningful characters and missed case variants. Use shared filename validation and case folding. | tabs/settings_tab.py, core/inputs.py | Rejected dbms alongside DBMS, NUL and a colon. Preserved C++. | Fixed |
| BUG-013 P2 | Malformed roster JSON interrupted register changes. Validate structure and member types before using it. Reject the operation with a restore instruction and preserve the source. | core/registry.py | Invalid JSON blocked an edit and the old roll survived. Register transfer, restore and recovery checks passed. | Fixed |
| BUG-014 P2 | Protected settings assumed strings and saves shared a temporary name. Validate types, read UTF-8 with optional BOM and replace through unique temporary files. | settings_manager.py, core/protection.py | Unicode round-trip, invalid type and simulated replacement failure passed. Previous settings remained readable with no temporary file left. | Fixed |
| BUG-015 P2 | The file logger depended on the Windows code page. Use UTF-8, rotate at 5 MB and keep three previous logs. | main.py | A temporary handler wrote and read Devanagari and emoji intact. Desktop startup passed. | Fixed |
| BUG-016 P2 | Vector checks came after a permissive decoder. Validate protection markers first. Manual saves could evict restore points, so keep separate limits of 7 manual, 7 daily and 2 safety copies within 7 days. | core/register_backup.py, core/diagnostics.py, tabs/register_tools.py | Ten manual copies pruned to seven without losing the safety copy. Protected backup, restore, diagnostics and undo passed. | Fixed |
| BUG-017 P2 | Startup already creates missing history tables and indexes. Older student columns could still accept nulls. Add insert and update guards on affected registers and version unversioned schemas without rebuilding parent tables. | core/registry.py, core/history.py | A temporary old schema rejected a null roll and accepted a valid record. Existing rows are preserved. No claim about the contents of any live database. | Fixed |
| BUG-018 P2 | Automatic and manual cleanup could block Tk. Use the maintenance worker and defer scheduled work during capture. The reported permanent orphan was not reproduced. Existing file discovery retries locked paths independently of deleted evidence rows. | main.py, ui.py, tabs/cleanup_tab.py | Retention tests covered locked-file retry, changed previews, fixed cutoffs and database-only removal. Cleanup screen passed. | Fixed |

## Desktop behavior and release engineering

| ID | Verified behavior and change | Files | Verification | Status |
|---|---|---|---|---|
| BUG-002 P3 | The reported uncaught TypeError was incorrect. PIL raised an already handled image error. The modal could lose its parent grab. Guard missing references, close both images and restore the parent on dismissal, Escape or window close. | tabs/live_capture_tab.py | A real Tk window regained its grab with a missing reference. The unit test also confirmed no approval. | Fixed |
| BUG-019 P2 | Preview sizes assumed a fixed scale and later duplicates overwrote the first. Fit into logical bounds with preserved aspect ratio and keep the first comparison. | tabs/enrollment_tab.py | Two conflicting matches retained the first student and crop, with no samples added. Enrollment, partial upload and undo passed. | Fixed |
| BUG-020 P2 | Configuration assigned overlapping values twice and checked stale mail defaults. Consolidated flags, normalized the threshold to 0.6 and read the active mail settings. | config.py | Parsed module assignments for duplicates, resolved every exported name and tested both mail switch positions. | Fixed |
| BUG-021 P2 | Several secondary controls lacked keyboard handlers. Added the shared keyboard helper and Escape in experiment and calibration windows. Expression testing is an inline action. | ui.py, tabs/board_check.py, tabs/research.py, tabs/experiment_panel.py, emotion_overlay.py | Keyboard, board and saved-review checks passed. Physical touch behavior is untested. | Fixed |
| BUG-022 P2 | Monthly Word creation blocked Tk. Build off-thread, disable the button while preparing and return results on Tk. Schedule lecture export collection at idle. Full collection still runs on Tk to keep Tk finalizers off workers. | ui.py, tabs/reports_tab.py, tabs/live_capture_tab.py, tabs/dashboard_tab.py | Reopened a 1,001-row table including the header. The window processed 70 update cycles during the job. No worst-case GC pause measurement. | Partially Fixed |
| BUG-023 P3 | Some disabled text was hard to read. Set darker disabled foregrounds in enrollment, capture and student deletion. | tabs/enrollment_tab.py, tabs/live_capture_tab.py, tabs/students_tab.py | Calculated 5.00 and 5.63 to 1 on the two reported backgrounds. Enrollment progress uses a separate 4.49 to 1 pair. This is a readability change, not WCAG certification. | Fixed |
| BUG-024 P3 | The browser intentionally excludes technical score CSVs. Explain that scope, distinguish bulk deletion and align the monthly Word style with lecture reports. | tabs/reports_tab.py | Filter and removal checks passed. Loaded 1,004 files and reopened the monthly DOCX. | Fixed |
| BUG-025 P3 | Fixed width and limited scroll padding caused poor wrapping. Derive status wrap width from the scaled container and add space to the zone hint. | tabs/live_capture_tab.py, tabs/settings_tab.py | Settings and display rehearsals passed at 125%. Stock CTk arrows remain and may rasterize unevenly. | Partially Fixed |
| BUG-026 P3 | Mixed message boxes and table controls. Standardized on Windows message boxes, styled the timeline selector and switched to CTk scrolling. | main.py, tabs/insights.py, /scripts/package_windows.py | Timeline, saved review and settings opened. Native input prompts remain. No replacement application icon was supplied or added. | Partially Fixed |
| BUG-027 P3 | Child leave events reset the row color and instant lectures printed a repeated time. Check pointer containment at idle and omit identical end times. | tabs/dashboard_tab.py | Simulated child leave events with pointer positions inside and outside a real Tk row. Only the outside case reset the color. Checked equal times and dashboard recovery. | Fixed |
| BUG-028 P3 | Busy close attempts were silent and diagnostics were single use. Show a wait message and replace prior diagnostic results on rerun. | tabs/register_tools.py, tabs/draft_review.py | Both locked close handlers kept the window and set the message. Ran diagnostics twice in the same window. Register tools and draft rehearsal passed. | Fixed |
| BUG-029 P3 | A disappearing backup interrupted listing and zero FPS looked missing. Skip vanished paths while retaining row alignment, distinguish zero from missing and handle a missing parent window handle. | tabs/register_tools.py, tabs/insights.py, tabs/board_check.py | Removed-path fixture returned safely. Table showed 0.0 and a dash in separate rows. Board check passed. | Fixed |
| BUG-030 P3 | Pending expiry and navigation callbacks could outlive shutdown. Cancel both timers. Escape covers visible results and closes an already covered window. | main.py, tabs/result_review.py | Navigation and shutdown passed. Generated Escape on a covered review and verified the window closed. | Fixed |
| BUG-031 P3 | The context argument suggested GPU while the local runtime already selected CPU. Default it to CPU, show an ellipsis while analyzing and close enrollment reference files promptly. | face_recognition_module.py, emotion_overlay.py, tabs/enrollment_tab.py | Bundled CPU recognition, expression model and enrollment ran successfully. No GPU support claim. | Fixed |
| BUG-032 P3 | Some legacy scripts still have test references. Excluded standalone tools from the installer, cleaned config text and gallery logging, added camera close and bounded reconnect backoff. | /scripts/package_windows.py, config.py, core/database.py, core/cameras.py, tabs/enrollment_tab.py, tabs/live_capture_tab.py, /DEPLOYMENT.md | Simulated camera handoff, offline feeds and recovery passed. Broad exceptions remain in older callbacks. Legacy LAN feeds may be unencrypted. | Partially Fixed |
| BUG-033 P2 | Runtime requirements included unused packages. Training needed a separate dependency list and the installer guard could be optimized away. Split dependencies and reject private files with an unconditional exception. | /requirements.txt, /requirements-training.txt, /requirements-legacy.txt, /scripts/package_windows.py, /DEPLOYMENT.md | Built and extracted the Windows x64 installer and checked its contents. Build still targets Python 3.14. Signing requires a publisher certificate. | Partially Fixed |
| BUG-034 P4 | The prototype is a local, untracked design artifact. Marked it as historical in the project README and left the owner's file intact. | /README.md | Confirmed it is outside the desktop payload. The local HTML itself still contains mock controls and external fonts. | Partially Fixed |
| BUG-035 P3 | Matrix coloring selected unrelated tables. Restrict selectors to matrix bodies and add column header scope. | /scripts/experiments.py | Generated HTML had 12 marked matrices among 16 tables. Both color rules were scoped. Verified the output manifest. Existing trial files were left untouched. | Fixed |
| BUG-036 P2 | Reproduced the alignment deprecation warning. Constrain scikit-image below the documented removal version 2.2 pending an InsightFace migration. | /requirements.txt | Installed and extracted runtimes completed inference. The warning remains visible. Revalidate embeddings before changing alignment code. | Partially Fixed |

## Test record

- Windows x64, Python 3.14. Ran `venv\Scripts\python.exe -B -X utf8 -m unittest discover -s tests`. All 228 tests passed in 24.55 seconds. The 18 cases in [test_audit_regressions.py](tests/test_audit_regressions.py) include the expected simulated SMTP failure. No mail left the machine.
- Built with [package_windows.py](scripts/package_windows.py), extracted into a temporary path with spaces, checked that there was no classroom data directory and compared shipped Python source files byte for byte. The standalone utilities listed in the packager were absent. No in-place upgrade was performed.
- Ran the bundled interpreter against `check_recovery`, `check_register_tools`, `check_settings`, `check_saved_review`, `check_draft_review`, `day_one --day-two --check` and `smoke_gui`. All passed. This exercised real Tk windows, local inference and generated feeds, including frozen, duplicate, recovered and offline frames, stop during inference, 200 students, 12 saved views and damaged drafts.
- Additional source runs covered reports, retention, keyboard navigation, board checks, result review, display scaling, register editing and class backup. The 200-student backup rehearsal used 1,000 generated photos and exercised restore and undo. Timing samples describe this PC only.
- Ran `Run Experiments.cmd --check` and verified the generated folder with `scripts/experiments.py --verify <folder> --check-models`. Generated reports and local model files are excluded from Git.
- Updated [deployment notes](DEPLOYMENT.md), [project guide](PROJECT_GUIDE.md) and [register test notes](REGISTER_TESTS.md). The installer is local, unsigned and has SHA-256 `4e4ee807d163003cd58ff72cb7b71f396fdef9859f706691465f689a108492f9`.

## Readiness

**81.7/100, supervised beta.** The original 13 numeric entries total 959, giving 73.8 rather than the stated 74.5. The same unweighted categories below total 1,062. These are engineering judgments. The score does not measure face recognition accuracy.

| Category | Before | Now | Basis |
|---|---:|---:|---|
| Functionality | 78 | 89 | Full isolated capture, recovery and export runs |
| UI design | 78 | 82 | Clearer controls, some native widget differences |
| User experience | 76 | 84 | Visible failure states and safer review |
| Frontend code | 72 | 78 | Better callback handling, large tabs remain |
| Backend | 70 | 85 | Mail validation, serialized gallery operations |
| Database | 76 | 86 | Transaction and schema tests, local timestamp limits |
| Security and privacy | 75 | 83 | No pickle execution, protected storage, Windows account trust remains |
| Performance | 74 | 81 | Background exports and cleanup, GC pauses still possible |
| Accessibility | 70 | 78 | Better contrast and keyboard support, no touch verification |
| Error handling | 72 | 84 | Corrupt inputs, unavailable files and rollback tested |
| Feature completeness | 77 | 81 | Offline workflow and mail connection test |
| Architecture | 73 | 77 | Shared validation and workers, some legacy code remains |
| Production readiness | 68 | 74 | Rebuilt package tested, signing and field evidence outstanding |

**Upgrade caution.** Keep the old backup and Windows account. The current register continues to use its protected records. Students stored exclusively in a legacy pickle need re-enrollment before relying on their matches. The application deliberately leaves those files unread. Do not assume an empty legacy gallery means a student was absent.

**Release limits.** No physical USB or CCTV/RTSP feeds, touch smartboard, live SMTP account, clean second Windows PC or real student cohort were tested. Before wider rollout, verify the intended classroom hardware, sign and test the upgrade, and measure false marks and missed students against independently reviewed attendance. Keep faculty review and ERP entry manual. No application login was added.
