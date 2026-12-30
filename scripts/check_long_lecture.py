"""Accelerated three-hour storage and recovery rehearsal using generated data only."""
from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import gc
import sys

import cv2
import numpy as np
import win32api
import win32process

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from core.attendance import Capture, Detection, Lecture, Policy
from core.history import History
from report_generator import ReportGenerator


def working_set():
    return win32process.GetProcessMemoryInfo(win32api.GetCurrentProcess())["WorkingSetSize"] / 2**20


def run(folder):
    keys = tuple(f"Demo{i:03}" for i in range(200))
    lecture = Lecture("Long rehearsal", keys, Policy(), "09:00", strict_timing=True)
    history = History(folder)
    start = datetime(2026, 1, 1, 9)
    digests = []
    baseline = working_set()
    for step in range(120):
        elapsed = step * 90
        stamp = (start + timedelta(seconds=elapsed)).strftime("%H:%M:%S")
        views = []
        for camera in (1, 2):
            frame = np.full((1080, 1920, 3), 50 * camera, np.uint8)
            cv2.putText(frame, stamp, (30, 90), 0, 2, (255,255,255), 3)
            ok, jpeg = cv2.imencode(".jpg", frame)
            assert ok
            digests.append(sha256(jpeg).digest())
            # Last two students have one shared checkpoint and no sightings respectively.
            faces = [Detection((10,10,65,65), key, .85, "strong", sample=np.ones(512, np.float32))
                     for key in keys[:199 if step == 0 else 198]]
            views.append(Capture(stamp, faces, jpeg.tobytes(), camera, step+1, {"elapsed_s":elapsed}))
        history.checkpoint(lecture, views, [], release_images=True)
        lecture.append_checkpoint(views)
        assert all(v.image is None for v in views)
        if (step+1) % 30 == 0:
            print(f"{step+1} checkpoints, working set {working_set():.1f} MiB", flush=True)
    assert sum(f.sample is not None for v in lecture.captures for f in v.detections) == 198*8 + 1
    expected = lecture.assess()
    assert expected[0][keys[-1]] == "Not detected" and expected[0][keys[-2]] == "Review"
    assert all(expected[0][k] == "Present" and expected[1][k] == 120 for k in keys[:-2])
    print(f"Live working set change {working_set()-baseline:+.1f} MiB, including synthetic vectors")
    draft = lecture.draft_id
    del lecture, views, faces, frame, jpeg
    gc.collect()
    restored = History(folder).recover(draft, release_images=True)
    assert restored.assess() == expected and all(v.image is None for v in restored.captures)
    with patch("report_generator.REPORTS_DIR", folder):
        doc, _ = ReportGenerator().lecture_report(restored, "12:00")
    assert sum(v.image is not None for v in restored.captures) == 2
    assert not history.unfinished() and history.view_count(Path(doc).stem) == 240
    for view, digest in zip(restored.captures, digests, strict=True):
        assert sha256(view.image_bytes()).digest() == digest
    print("120 checkpoints, 240 photos, 200 attendance proposals and recovery passed")


if __name__ == "__main__":
    with TemporaryDirectory() as root:
        run(Path(root) / "reports")
