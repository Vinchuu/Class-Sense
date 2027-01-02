"""Known-shift four-frame reconstruction on one public fixture, offline only."""
from pathlib import Path
import sys
import json
from tempfile import TemporaryDirectory

import cv2
import numpy as np
import skimage

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"src"))
from core.experiment_manifest import load_fixture
from core.inference import embed_crops, norm_crop
from core.registry import unit
from face_recognition_module import FaceRecognitionModule


def variants(crop, width):
    # Model four observations with known half-pixel offsets and a common optical blur.
    grid = cv2.resize(crop, (2*width, 2*width), interpolation=cv2.INTER_AREA)
    grid = cv2.GaussianBlur(grid, (3,3), .8)
    merged = np.empty_like(grid)
    for y in range(2):
        for x in range(2):
            sample = grid[y::2, x::2].copy()
            merged[y::2, x::2] = sample
            yield cv2.resize(sample, (112,112), interpolation=cv2.INTER_CUBIC)
    yield cv2.resize(merged, (112,112), interpolation=cv2.INTER_CUBIC)


def run():
    image = load_fixture(Path(skimage.__file__).parent/"data/astronaut.png")
    with TemporaryDirectory() as work:
        engine = FaceRecognitionModule(experiment_root=Path(work)/"trial")
        yield from evaluate(engine, image)


def evaluate(engine, image):
    face = max(engine.app.get(image), key=lambda f:f.det_score)
    crop = norm_crop(image, face.kps)
    for width in (8,12,16,24,40):
        embeddings = embed_crops(engine.app.models["recognition"], variants(crop, width))
        scores = [float(unit(v) @ unit(face.embedding)) for v in embeddings]
        yield dict(width=width, single_mean=round(float(np.mean(scores[:4])), 4),
                   single_best=round(max(scores[:4]), 4), reconstructed=round(scores[4], 4))
if __name__ == "__main__":
    print(json.dumps(list(run())))
