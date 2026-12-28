# Running ClassSense on Windows

Use the packaged build for a demo PC. Use a source checkout if you need to change the code or run the unit tests. Both keep application state under their own working folder.

## Install the packaged build

The unsigned x64 installer targets Windows with .NET Framework 4.8. Allow at least 2 GB of free space for extraction. The package includes Python and the model files.

1. Sign in to the Windows account that will own the register. Run `ClassSense-Setup.exe`.
2. Open **ClassSense** from Start. If the shortcut is missing, open `%LOCALAPPDATA%\ClassSense` in Explorer and run `Launch ClassSense.cmd`. The console shows startup errors.
3. Run `Practice-Day-2.cmd` before entering any real records. The [practice sequence](PROJECT_GUIDE.md#practice-with-two-cameras) exercises a frozen feed and a complete outage.

Setup refuses an existing destination. It doesn't migrate a previous installation. If the folder already contains records, close the app and preserve the complete folder, including `data` and `settings.json`. Deleting the installation to clear that error also deletes local records.

## Run from a checkout

Use 64-bit Python with Tk. The packaging script requires a Python 3.14 virtual environment. From the repository root in PowerShell, run

```powershell
py -3.14 -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe -m pip check
.\Practice-Day-2.cmd --check
```

The practice launcher creates a disposable copy. Once the model files are in place, run `.\run_app.bat` for the regular app. The launcher expects the environment to be named `venv`.

## Model files

The repository tracks the small stability predictor in `models/quality`, the expression GIFs and two model license files. The four ONNX files are separate. Obtain the weights under their applicable terms and keep these paths relative to the project root.

| File | Used for |
| --- | --- |
| `models/buffalo_l/det_10g.onnx` | SCRFD face detection |
| `models/buffalo_l/w600k_r50.onnx` | ArcFace embeddings |
| `models/expression/facial_expression_recognition_mobilefacenet_2022july.onnx` | Optional expression display |
| `models/anti_spoof/anti-spoof-mn3.onnx` | Live photo and screen warnings |

Recognition needs the first two files. Building the installer requires all four. Check the distribution terms before sharing a build. Keep the license files next to their respective models.

## Build and check an installer

The builder uses the .NET Framework x64 C# compiler and a local runtime cache. Rebuild the cache after changing Python or any dependency. The first command below refreshes the cache and exits. The second produces the installer and its SHA-256 file in `dist`.

```powershell
.\venv\Scripts\python.exe -B scripts\package_windows.py --runtime
.\venv\Scripts\python.exe -B scripts\package_windows.py
Get-FileHash .\dist\ClassSense-Setup.exe -Algorithm SHA256
Get-Content .\dist\ClassSense-Setup.sha256
```

Compare the two hashes. Then extract to a fresh temporary folder. This avoids touching the normal installation or creating a Start menu shortcut.

```powershell
$dest = Join-Path $env:TEMP ("ClassSense-" + [guid]::NewGuid())
$setup = Start-Process -FilePath ".\dist\ClassSense-Setup.exe" -ArgumentList '--extract', ('"' + $dest + '"') -Wait -PassThru
if ($setup.ExitCode -ne 0) { throw "Extraction failed" }
if (Test-Path (Join-Path $dest 'data')) { throw "Unexpected classroom data in package" }
Push-Location $dest
try {
    .\Practice-Day-2.cmd --check
    .\runtime\python.exe -E -s -B -X utf8 scripts\smoke_gui.py
} finally {
    Pop-Location
}
```

The extracted copy stays in `$dest` for inspection. Check that the packaged `Class register.xlsx` is still blank. Never fill in the tracked template itself. The packager includes that file by name.

## Older installations

The app loads student references from the protected SQLite register. It skips old pickle galleries
because opening an untrusted pickle can execute code. Keep the original files for recovery. Check
the register and saved rosters for missing profiles before starting a lecture. Re-enroll students
who existed only in that legacy gallery. New standalone gallery saves use a separate protected
\`.vectors\` file. Existing pickle files are left untouched.

Camera addresses are protected on disk. Plain HTTP and RTSP feeds still carry data over the
network without transport encryption. Use approved camera networks and check the source settings.

## Troubleshooting

| Symptom | First check |
| --- | --- |
| App closes during startup | Run the console launcher and read the first missing package or model path. Check the working copy you launched. |
| Protected photos won't open | Use the Windows account that created them. Copying the SQLite file alone doesn't transfer the account's keys. |
| Register prevents startup | Close ClassSense. Run `Recover register.cmd`, select the semester and verify the dated backup before confirming replacement. The tool keeps a copy of the old database. |
| Preview lags while recognition runs | Try `ClassSense Light.cmd`. It caps inference at two threads. Check the same input with `Benchmark Light.cmd --check` before comparing timings. |
| A camera stays offline | Check the configured line number, USB index or stream address. Close other camera apps and test each source separately. |
| Word report is missing a photo | Check the original DOCX and the lecture date. See [evidence storage](PROJECT_GUIDE.md#evidence-and-retention). |

The packaged checks use synthetic records and local sample images. A successful run leaves physical camera placement, touch behaviour on the target board and actual mail delivery untested.

## Publisher builds

The default build creates an unsigned local installer for classroom rehearsals. For
distribution, use a Windows SDK shell with SignTool and a trusted code-signing
certificate in the current user's personal store. Set `CLASSSENSE_SIGN_CERT` to the
certificate thumbprint and `CLASSSENSE_TIMESTAMP_URL` to the publisher's HTTPS
timestamp endpoint. No private key belongs in this repository.

```powershell
.\venv\Scripts\python.exe scripts/package_windows.py --release
Get-AuthenticodeSignature .\dist\ClassSense-Release.exe
```

The release build signs the staged installer with SHA-256, checks the timestamp
and verifies the signature before replacing the previous release. A failed build
leaves the old release intact. Check the command exit status before distributing it.

## Camera and retention settings

Use HTTPS or RTSPS where supported. Saving a changed HTTP or RTSP source asks for
confirmation because the local Windows encryption does not protect network traffic.
An existing feed remains available. Keep older CCTV hardware on a trusted network.

New lecture and draft retention timestamps use UTC. The 15-day period starts with
the first saved checkpoint when one exists. The dashboard and cleanup preview show
local time. Older timestamps without an offset use the Windows local time zone.
If historical files came from a different time zone, review the cleanup preview
on the original PC before migration. Invalid timestamps require manual inspection.
