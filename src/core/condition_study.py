"""Paired condition tests on one known image. No register or demographic labels."""
from collections import Counter
from hashlib import sha256
from itertools import product

import cv2
import numpy as np

from core.attendance import Lecture, Policy
from core.image_trials import MODES, WIDTHS, TRANSFORMS, views, overlap, MIN_OVERLAP
from core.registry import unit

CONDITIONS = (*TRANSFORMS, "Tilt left", "Tilt right")


def frames(photo, box):
    for width, condition, region, frame in views(photo, box):
        yield width, condition, region, frame
        if condition != "Clear":
            continue
        l, t, r, b = region
        corners = np.array([[(l, t), (r, t), (r, b), (l, b)]], dtype=np.float32)
        for angle, label in ((20, "Tilt left"), (-20, "Tilt right")):
            matrix = cv2.getRotationMatrix2D(((l+r)/2, (t+b)/2), angle, 1)
            rotated = cv2.warpAffine(frame, matrix, frame.shape[1::-1], borderValue=(127,)*3)
            points = cv2.transform(corners, matrix)[0]
            bounds = (*points.min(axis=0), *points.max(axis=0))
            yield width, label, bounds, rotated


def study(engine, photo):
    from copy import copy
    engine = copy(engine)
    engine.db = copy(engine.db)
    face = max(engine.app.get(photo), key=lambda f: f.det_score)
    engine.db.data = {"fixture": [unit(face.embedding)]}
    engine.originals, engine.recent = engine.db.data, {}
    for width, label, region, frame in frames(photo, face.bbox):
        digest = sha256(frame.tobytes()).hexdigest()
        for mode in MODES:
            trial = Lecture("study", ("fixture",), Policy(), "", balanced=mode == "Balanced")
            capture, _ = engine.observe(frame, trial, "")
            best = max(capture.detections, key=lambda d: overlap(d.box, region), default=None)
            detected = best is not None and overlap(best.box, region) >= MIN_OVERLAP
            result = best.decision if detected else "not found"
            yield dict(mode=mode, condition=label, pixels=width, frame=digest, outcome=result,
                       matched=int(detected and best.student == "fixture" and result in ("strong", "probable")))


def summarize(rows):
    if Counter((r["mode"], r["condition"], r["pixels"]) for r in rows) != Counter(
            product(MODES, CONDITIONS, WIDTHS)):
        raise ValueError("Incomplete or duplicate condition comparison.")
    signatures = {}
    totals = {}
    for r in rows:
        key = r["condition"], r["pixels"]
        if signatures.setdefault(key, r["frame"]) != r["frame"]:
            raise ValueError("Mismatched images across modes.")
        for group in (r["condition"], f'{r["pixels"]} px'):
            counts = totals.setdefault(group, {}).setdefault(r["mode"], Counter())
            counts.update(total=1, matched=r["matched"], detected=int(r["outcome"] != "not found"))
    return totals
