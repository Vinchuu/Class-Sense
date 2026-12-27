"""Reproducible CPU smoke benchmark. No cameras, student data or email."""
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from statistics import median
import sys

import cv2
import numpy as np
import skimage

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import config
from face_recognition_module import FaceRecognitionModule
from core.attendance import Detection, Lecture, Policy
from core.registry import unit


def measure(name, operation, repetitions):
    result = operation()
    times = []
    for _ in range(repetitions):
        start = perf_counter()
        result = operation()
        times.append(1000 * (perf_counter() - start))
    print(f"{name} median {median(times):.2f} ms over {repetitions} runs", flush=True)
    return result


def scene_benchmark(photo):
    """Illustrate the warning boundary with a local fixture and deterministic changes."""
    from core.frame_history import FrameHistory
    stamp = photo.copy()
    cv2.putText(stamp, "10:59", (3,24), 0, .65, (255,255,255), 2)
    jpeg = cv2.imdecode(cv2.imencode(".jpg", photo, [cv2.IMWRITE_JPEG_QUALITY, 60])[1],
                        cv2.IMREAD_COLOR)
    noise = np.random.default_rng(701).normal(0, 3, photo.shape)
    noisy = np.clip(photo + noise, 0, 255).astype(np.uint8)
    moved = photo.copy()
    moved[175:199, 100:124] = 255
    for title, probe in (("Clock",stamp), ("JPEG 60",jpeg), ("Noise",noisy),
                         ("Local change",moved), ("One pixel shift",np.roll(photo,1,axis=1))):
        history = FrameHistory()
        history.compare_scene(1, 1, photo)
        print(f"{title} low-change warning", history.compare_scene(1, 2, probe) == 1)
    history = FrameHistory()
    large = cv2.resize(photo, (1920,1080))
    for i in range(8):
        history.compare_scene(1, i+1, np.roll(large, 32*(i+1), axis=1))
    points = iter(range(9, 30))
    measure("Scene comparison / 1080p", lambda: history.compare_scene(1, next(points), large), 20)


def benchmark(root):
    config.DATA_DIR = root
    config.ENCODINGS_FILE = root / "empty.pkl"
    engine = FaceRecognitionModule()
    import win32api
    import win32process

    def memory():
        stats = win32process.GetProcessMemoryInfo(win32api.GetCurrentProcess())
        print("Process working set %.1f MiB, peak %.1f MiB" %
              (stats["WorkingSetSize"]/2**20, stats["PeakWorkingSetSize"]/2**20))
    from core.performance import LIGHT,THREADS
    from core.inference import embedding_limit
    batch_dim = engine.app.models["recognition"].session.get_inputs()[0].shape[0]
    print("Light mode", LIGHT, "inference threads", THREADS,
          "ArcFace batch limit", embedding_limit(batch_dim, LIGHT, THREADS))
    print("Synthetic load test only. Timing depends on other running applications.")
    memory()
    print("Recognition input", engine.app.models["recognition"].session.get_inputs()[0].shape)
    rng = np.random.default_rng(42)
    engine.db.data = {str(i): [unit(rng.normal(size=512)) for _ in range(5)] for i in range(200)}
    probes = rng.normal(size=(100, 512)).astype(np.float32)
    roster = tuple(engine.db.data)
    for size in (90, 100, 150, 200):
        batch = rng.normal(size=(size, 512)).astype(np.float32)
        measure(f"Shortlist / {size} probes and students",
                lambda: engine.db.candidates(batch, roster[:size]), 10)
    measure("100 probes / 200 students", lambda: engine.db.rank_batch(probes, roster), 20)
    if hasattr(engine.db, "candidates"):
        measure("Decision shortlist", lambda: engine.db.candidates(probes, roster), 20)
    # Read the bundled fixture directly so offline runs never trigger a download.
    photo = cv2.imdecode(np.fromfile(Path(skimage.__file__).parent / "data/astronaut.png",
                                    dtype=np.uint8), cv2.IMREAD_COLOR)
    if photo is None:
        raise ValueError("Cannot read the offline benchmark fixture.")
    scene_benchmark(photo)
    tile = cv2.resize(photo[:300, 75:375], (270, 270))
    frame = np.tile(tile, (3, 4, 1))
    engine.db.data["sample"] = [unit(engine.app.get(photo)[0].embedding)]
    for balanced in (False, True):
        lecture = Lecture("Trial", (*roster, "sample"), Policy(), "09:00", balanced=balanced)
        capture, _ = measure("Balanced" if balanced else "Fast",
                             lambda: engine.observe(frame, lecture, "09:10"), 3)
        print(len(capture.detections), "faces,", sum(f.student == "sample" for f in capture.detections),
              "matched sample,", [round(f.score, 3) for f in capture.detections])
        memory()

    # Keep this separate from model inference and the normal roster shortlist.
    gallery = rng.standard_normal((5000, 5, 512), dtype=np.float32)
    gallery /= np.linalg.norm(gallery, axis=2, keepdims=True)
    gallery[:200, 1:3] = gallery[:200, :1]
    batch[::3] = gallery[:200:3, 0]
    engine.db.data.update({f"outside{i}": list(row) for i, row in enumerate(gallery)})
    import tracemalloc
    enrollment = gallery[-1]
    measure("Enrollment / five probes and 5,200 students",
            lambda: engine.db.enrollment_matches(enrollment), 5)
    tracemalloc.start()
    try:
        _, peak, owner = engine.db.enrollment_matches(enrollment, include_owner=True)
        temporary = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert owner == "outside4999" and peak > .9999
    print(f"Enrollment temporary allocations, traced peak {temporary/2**20:.2f} MiB")
    faces = [Detection((), key, .7, "strong") for key in roster]
    conflicts = measure("Semester check / 200 probes and 5,000 outside students",
                        lambda: engine.db.roster_conflicts(batch, faces, roster, engine.db.data, Policy()), 5)
    assert conflicts == set(range(0, 200, 3)), "Unexpected synthetic semester conflicts"


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        benchmark(Path(folder))
