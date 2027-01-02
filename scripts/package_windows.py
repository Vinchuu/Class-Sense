"""Build an offline Windows x64 installer from the validated local runtime."""
from pathlib import Path
import argparse
import re
import hashlib
import os
import shutil
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "dist"
BUILD = ROOT / "build"
BASE = Path(sys.base_prefix)
PACKAGES = """numpy numpy.libs scipy scipy.libs cv2 PIL customtkinter darkdetect packaging
docx lxml onnx onnxruntime insightface google ml_dtypes flatbuffers
skimage lazy_loader imageio tifffile networkx requests certifi charset_normalizer
idna urllib3 tqdm colorama easydict typing_extensions.py six.py
sympy mpmath skimage.libs sklearn joblib threadpoolctl.py yaml _yaml
pywin32_system32 win32 win32com pythoncom.py pywin32.pth openpyxl et_xmlfile""".split()


def add(zipper, path, dest):
    def walk():
        for folder, dirs, names in os.walk(path):
            dirs[:] = [d for d in dirs if d not in {"__pycache__","tests","test","idlelib","ensurepip","site-packages"}]
            for name in names:
                yield Path(folder) / name
    files = walk() if path.is_dir() else [path]
    for f in files:
        if not f.is_file() or f.is_symlink() or f.suffix.lower() in {".pyc",".pyo",".whl"}:
            continue
        sub = f.relative_to(path)
        if any(x in sub.parts for x in ("__pycache__","tests","test","idlelib","ensurepip","site-packages")):
            continue
        zipper.write(f, dest if f == path else dest / sub)


def runtime(target):
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=2) as z:
        for name in ["DLLs","Lib","tcl","python.exe","pythonw.exe","LICENSE.txt"]:
            add(z, BASE/name, Path("runtime")/name)
        for path in BASE.glob("*.dll"):
            add(z, path, Path("runtime")/path.name)
        dest = Path("runtime/Lib/site-packages")
        for site in (BASE/"Lib/site-packages", Path(sys.prefix)/"Lib/site-packages"):
            for name in PACKAGES:
                path = site/name
                if path.exists():
                    add(z, path, dest/name)
            for path in site.glob("*.dist-info"):
                name = path.name.split("-")[0].lower()
                if name in {x.lower() for x in PACKAGES} | {"pillow","python_docx","pywin32","scikit_image",
                    "scikit_learn","opencv_python","opencv_python_headless","protobuf","pyyaml","typing_extensions","threadpoolctl","six"}:
                    add(z, path, dest/path.name)


def check_payload(names):
    for name in names:
        parts = name.replace("\\", "/").lower().split("/")
        if (".." in parts or parts[0] in ("", "data", "docs", "experiments", "previews")
                or parts[-1].endswith((".sqlite", ".sqlite-wal", ".sqlite-shm", ".pkl", ".csreg",
                                        ".vectors", ".db", "settings.json", "lecture_rosters.json"))):
            raise RuntimeError(f"Private or unexpected file in installer payload: {name}")


def sign_release(exe, thumbprint, timestamp):
    if not re.fullmatch("[0-9a-fA-F]{40}", thumbprint or ""):
        raise ValueError("Provide the publisher certificate thumbprint in CLASSSENSE_SIGN_CERT.")
    if not timestamp or not timestamp.startswith("https://"):
        raise ValueError("Provide an HTTPS timestamp service in CLASSSENSE_TIMESTAMP_URL.")
    tool = shutil.which("signtool.exe")
    if not tool:
        raise RuntimeError("Run from a Windows SDK developer shell with SignTool available.")
    subprocess.run([tool, "sign", "/sha1", thumbprint, "/fd", "SHA256",
                    "/tr", timestamp, "/td", "SHA256", str(exe)], check=True)
    subprocess.run([tool, "verify", "/pa", "/all", "/tw", str(exe)], check=True)


def build():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--runtime", action="store_true")
    mode.add_argument("--release", action="store_true", help="Require a verified publisher signature")
    args = parser.parse_args()
    if sys.platform != "win32" or sys.version_info[:2] != (3,14) or sys.prefix == sys.base_prefix:
        raise RuntimeError("Build with the development Python 3.14 venv on Windows.")
    BUILD.mkdir(exist_ok=True)
    OUT.mkdir(exist_ok=True)
    cache = BUILD/"runtime.zip"
    if args.runtime or not cache.exists():
        runtime(BUILD/"runtime.partial")
        (BUILD/"runtime.partial").replace(cache)
    print("Runtime ready",cache.stat().st_size,flush=True)
    if args.runtime:
        return
    payload = BUILD/"ClassSense.zip"
    shutil.copyfile(cache,payload)
    with zipfile.ZipFile(payload,"a",zipfile.ZIP_DEFLATED,compresslevel=2) as z:
        for name in ["src","assets/ClassSense.ico","assets/expressions","Class register.xlsx","REGISTER_TESTS.md","TEACHER_TRIAL.md","MONTH_PLAN.md","README.md","PROJECT_GUIDE.md","PROJECT_EXPLANATION.md","scripts/smoke_gui.py",
                     "scripts/check_register_tools.py","scripts/check_register_gui.py","scripts/check_navigation.py","scripts/check_keyboard.py","scripts/check_reports.py","scripts/check_retention.py","scripts/check_settings.py","scripts/check_controls.py","scripts/check_workflow.py","scripts/check_board.py","scripts/check_display.py","scripts/check_result_review.py","scripts/check_saved_review.py","scripts/check_draft_review.py","scripts/check_recovery.py","scripts/check_long_lecture.py",
                     "scripts/day_one.py","scripts/practice_camera.py","Practice-Day-2.cmd","Recover register.cmd","scripts/recover_register.py","scripts/check_class_backup.py","scripts/benchmark.py","Benchmark Light.cmd","scripts/evaluate.py","scripts/experiments.py","Run Experiments.cmd","scripts/paired_trials.py","Run Paired Trials.cmd","DEPLOYMENT.md","Launch ClassSense.cmd","ClassSense Light.cmd",
                     "scripts/presentation_study.py","scripts/motion_study.py","scripts/stability_version.py",
                     "research/motion_study.json","research/presentation_study.json",
                     "scripts/train_stability.py","scripts/reconstruction.py","research/reconstruction.json",
                     "scripts/profile_dense.py","research/dense-light.json",
                     "scripts/day20_report.py","Run Camera Study.cmd","scripts/condition_study.py","research/condition-study.json",
                     "research/attendance-regression.json","scripts/attendance_regression.py",
                     "research/stability-candidates.json","scripts/stability_candidates.py",
                     "research/visitor-margin.json","scripts/visitor_margin.py",
                     "research/day20-v1.json","research/day20-v1/manifest.json","research/day20-v1/report.html",
                     "research/day20-v1/scores.csv","research/day20-v1/cases.csv","research/day20-v1/failures.csv",
                     "models/quality/stability.npz","models/quality/experiment.json",
                     "models/buffalo_l/det_10g.onnx","models/buffalo_l/w600k_r50.onnx",
                     "models/expression/facial_expression_recognition_mobilefacenet_2022july.onnx",
                     "models/expression/LICENSE","models/anti_spoof/anti-spoof-mn3.onnx","models/anti_spoof/LICENSE"]:
            if not (ROOT/name).exists():
                raise FileNotFoundError(name)
            add(z, ROOT/name, Path(name))
        check_payload(z.namelist())
    csc = Path(os.environ["WINDIR"])/"Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    staged = BUILD/"ClassSense-Setup.exe"
    exe = OUT/("ClassSense-Release.exe" if args.release else "ClassSense-Setup.exe")
    subprocess.run([str(csc),"/nologo","/target:winexe","/win32icon:"+str(ROOT/"assets/ClassSense.ico"),"/platform:x64","/r:System.Windows.Forms.dll",
                    "/r:System.IO.Compression.dll","/r:System.IO.Compression.FileSystem.dll",
                    "/resource:ClassSense.zip,payload","/out:"+str(staged),str(ROOT/"scripts/Setup.cs")],cwd=BUILD,check=True)
    if args.release:
        sign_release(staged, os.getenv("CLASSSENSE_SIGN_CERT"), os.getenv("CLASSSENSE_TIMESTAMP_URL"))
    staged.replace(exe)
    with exe.open("rb") as f:
        digest = hashlib.file_digest(f,"sha256").hexdigest()
    exe.with_suffix(".sha256").write_text(digest+"  "+exe.name+"\n")
    print(exe,exe.stat().st_size,digest)


if __name__ == "__main__":
    build()
