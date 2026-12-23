"""Small neural head estimating ArcFace stability under image degradation."""
from pathlib import Path

import cv2
import numpy as np

WEIGHTS = Path(__file__).resolve().parents[2] / "models/quality/stability.npz"


def features(crop, raw):
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    low, high = cv2.pyrDown(gray), gray
    return np.array([np.linalg.norm(raw), gray.mean(), gray.std(),
                     np.mean(gray < 15), np.mean(gray > 240),
                     np.log1p(cv2.Laplacian(high,cv2.CV_32F).var()),
                     np.log1p(cv2.Laplacian(low,cv2.CV_32F).var()),
                     np.log1p(cv2.Sobel(high,cv2.CV_32F,1,0).var()),
                     np.log1p(cv2.Sobel(high,cv2.CV_32F,0,1).var())],dtype=np.float32)


class Stability:
    def __init__(self, path=WEIGHTS):
        with np.load(path, allow_pickle=False) as params:
            self.mean, self.scale = params["mean"], params["scale"]
            self.layers = [(params[f"w{i}"], params[f"b{i}"]) for i in range(3)]
        self.predict(np.zeros((1,9)))

    def predict(self, inputs):
        x = np.clip((np.asarray(inputs) - self.mean)/self.scale, -5, 5)
        for w,b in self.layers[:-1]:
            x = np.maximum(0,x@w+b)
        w,b = self.layers[-1]
        values = (x@w+b).reshape(-1)
        if not np.isfinite(values).all():
            raise ValueError("Invalid stability model output")
        return np.clip(values,0,1)


def second_view(policy, initial, mirror, pooled):
    """Only strengthen an existing, separated review candidate. Never create a strong match."""
    name, score, decision = policy.decide(initial)
    if decision != "review":
        return None
    for ranked in (mirror, pooled):
        candidate, _, status = policy.decide(ranked)
        if candidate != name or status not in ("probable", "strong"):
            return None
    return float(pooled[0][1])


def upper_face_views(aligned):
    """Suppress lower-face texture after alignment without modifying the source image."""
    masked = aligned.copy()
    masked[round(len(masked)*.60):] = 127
    return masked, cv2.flip(masked, 1)
