"""Compare detector coverage on repeated copies of one offline fixture."""
from pathlib import Path
from statistics import median
import json
import sys
from time import perf_counter
from tempfile import TemporaryDirectory

import cv2
import numpy as np
import skimage

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from core.cameras import detect
from core.experiment_manifest import load_fixture
from core.inference import Regions
from core.performance import LIGHT, THREADS
from face_recognition_module import FaceRecognitionModule


def scene(photo, box, size):
    left, top, right, bottom = map(int, box)
    pad = 20
    patch = photo[top-pad:bottom+pad, left-pad:right+pad]
    scale = size / (right-left)
    patch = cv2.resize(patch, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    h, w = patch.shape[:2]
    image = np.full((1080, 1920, 3), 127, np.uint8)
    centers = []
    for i in range(100):
        x, y = 120 + (i%10)*166, 50 + (i//10)*99
        image[y:y+h, x:x+w] = patch
        centers.append((x+w/2, y+h/2))
    return image, np.array(centers)


def measure(engine, frame, centers, mode):
    detector = Regions(engine.app)
    zones = [(x,y,56,56) for y in (0,44) for x in (0,44)] if mode == "Fixed" else []
    elapsed = []
    for run in range(4):
        start = perf_counter()
        faces = detect(detector, frame, mode != "Fast", zones)
        _, usable, _ = engine._quality_regions(frame, faces)
        if run:
            elapsed.append((perf_counter()-start)*1000)
    hits = set()
    for _, d, _ in usable:
        l, t, r, b = d.box
        x, y = centers.T
        inside = np.flatnonzero((l <= x) & (x <= r) & (t <= y) & (y <= b))
        if len(inside) == 1:
            hits.add(int(inside[0]))
    return dict(mode=mode, usable_targets=len(hits), extra_boxes=len(usable)-len(hits),
                detail_tiles=detector.detail_tiles, median_ms=round(median(elapsed), 1))


def run():
    photo = load_fixture(Path(skimage.__file__).parent / "data/astronaut.png")
    with TemporaryDirectory() as work:
        engine = FaceRecognitionModule(experiment_root=Path(work)/"trial")
        box = max(engine.app.get(photo), key=lambda f: f.det_score).bbox
        for size in (16, 24, 40):
            frame, centers = scene(photo, box, size)
            for mode in ("Fast", "Fixed", "Balanced"):
                yield dict(pixels=size, **measure(engine, frame, centers, mode))


if __name__ == "__main__":
    print(json.dumps(dict(light=LIGHT, threads=THREADS, rows=list(run())), indent=2))
