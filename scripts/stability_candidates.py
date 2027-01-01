"""Compare stability predictors on one public fixture, without updating installed weights."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from core.inference import embed_crops, norm_crop
from core.quality import features
from core.registry import unit


def distortions(crop):
    rng = np.random.default_rng(2020)
    for level in range(1, 9):
        yield "blur", cv2.GaussianBlur(crop, (0, 0), level * .6)
        yield "dim", cv2.convertScaleAbs(crop, alpha=1 - level * .1)
        small = cv2.resize(crop, (90 - level * 10,) * 2)
        yield "resolution", cv2.resize(small, (112, 112))
        noisy = crop + rng.normal(0, level * 6, crop.shape)
        yield "noise", np.clip(noisy, 0, 255).astype(np.uint8)
        covered = crop.copy()
        covered[-level * 8:] = 100
        yield "occlusion", covered


def predict(x, y, test):
    train = x[~test].astype(float)
    target = y[~test]
    center = target.mean()
    yield "median", np.full(test.sum(), np.median(target))
    mean = train.mean(axis=0)
    scale = train.std(axis=0).clip(min=1e-6)
    z = (train - mean) / scale
    probe = (x[test] - mean) / scale
    weights = np.linalg.solve(z.T @ z + np.eye(z.shape[1]), z.T @ (target - center))
    yield "ridge", np.clip(center + probe @ weights, 0, 1)
    distances = np.linalg.norm(probe[:, None, :] - z, axis=2)
    nearest = np.argsort(distances, axis=1)[:, :4]
    yield "four_neighbors", target[nearest].mean(axis=1)


def compare(engine, photo):
    face = max(engine.app.get(photo), key=lambda f: f.det_score)
    crop = norm_crop(photo, face.kps)
    labels, probes = zip(*distortions(crop))
    raw = embed_crops(engine.app.models["recognition"], [crop, *probes])
    x = np.stack([features(c, v) for c, v in zip(probes, raw[1:], strict=True)])
    y = np.array([unit(v) @ unit(raw[0]) for v in raw[1:]])
    network = engine.stability.predict(x)
    errors = {}
    for family in sorted(set(labels)):
        test = np.array(labels) == family
        estimates = dict(predict(x, y, test))
        estimates["installed_network"] = network[test]
        estimates["network_neighbors_mean"] = (network[test] + estimates["four_neighbors"]) / 2
        for name, values in estimates.items():
            errors.setdefault(name, {})[family] = float(np.mean(np.abs(values - y[test])))
    return {name: {"mae": round(float(np.mean(list(rows.values()))), 6),
                   "by_family": {k: round(v, 6) for k, v in rows.items()}}
            for name, rows in errors.items()}


if __name__ == "__main__":
    import skimage
    from core.experiment_manifest import load_fixture
    from face_recognition_module import FaceRecognitionModule

    photo = load_fixture(Path(skimage.__file__).parent / "data/astronaut.png")
    with TemporaryDirectory() as temp:
        engine = FaceRecognitionModule(experiment_root=Path(temp) / "trial")
        print(json.dumps(dict(fixture="astronaut.png", independent_identities=0,
                              probes_per_family=8, models=compare(engine, photo)), allow_nan=False))
