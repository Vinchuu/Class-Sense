"""Passive photo/screen risk for faculty review. No attendance decision here."""
import logging
from time import monotonic
from pathlib import Path
import cv2
import numpy as np
import onnxruntime as ort
from core.performance import session_options

MODEL = Path(__file__).resolve().parents[2] / "models/anti_spoof/anti-spoof-mn3.onnx"


class PresentationCheck:
    def __init__(self, path=MODEL):
        self.path = path
        self.session = None
        self.retry_after = 0.

    def check(self, frame, detections):
        for face in detections:
            face.spoof = None
        if not any(f.decision != "poor quality" and min(f.box[2]-f.box[0], f.box[3]-f.box[1]) >= 80
                   for f in detections):
            return "Insufficient detail"
        if monotonic() < self.retry_after:
            return "Unavailable"
        try:
            for face in detections:
                x, y, right, bottom = face.box
                if face.decision == "poor quality" or min(right-x, bottom-y) < 80:
                    continue
                if self.session is None:
                    options = session_options(auxiliary=True)
                    self.session = ort.InferenceSession(str(self.path), options, providers=["CPUExecutionProvider"])
                crop = cv2.resize(frame[y:bottom, x:right], (128, 128))
                rgb = crop[:, :, ::-1].astype(np.float32)
                rgb -= (151.2405, 119.5950, 107.8395)
                rgb /= (63.0105, 56.4570, 55.0035)
                tensor = np.ascontiguousarray(rgb.transpose(2, 0, 1)[None])
                scores = self.session.run(None, {self.session.get_inputs()[0].name: tensor})[0].ravel()
                if (scores.shape != (2,) or not np.isfinite(scores).all()
                        or abs(float(scores.sum()) - 1) > .001 or scores.min() < 0 or scores.max() > 1):
                    raise ValueError("Unexpected presentation model output")
                face.spoof = float(scores[1])
        except Exception:
            logging.exception("Photo screening unavailable")
            self.session = None
            self.retry_after = monotonic() + 30
            return "Partial" if any(f.spoof is not None for f in detections) else "Unavailable"
        return "Checked" if any(f.spoof is not None for f in detections) else "Insufficient detail"


def repeated_warnings(views):
    """A second camera at the same checkpoint is not a second event."""
    from collections import Counter
    by_point = {}
    for i, view in enumerate(views, 1):
        by_point.setdefault(view.checkpoint or i, set()).update(
            f.student for f in view.detections if f.student and f.flagged)
    counts = Counter(k for names in by_point.values() for k in names)
    return {k: n for k, n in counts.items() if n >= 2}


def screening_summary(views):
    """Include views omitted from compact evidence and preserve legacy records."""
    statuses = [v.metrics.get("screening") for v in views]
    flags = sum(f.flagged for v in views for f in v.detections)
    screened = [f for v in views if v.metrics.get("screening") in
                ("Checked", "Unavailable", "Partial", "Insufficient detail") for f in v.detections]
    parts = []
    if screened:
        checked = sum(f.spoof is not None for f in screened)
        parts.append(f"Screened {checked}/{len(screened)} face observations")
    if flags:
        parts.append(f"{flags} possible photo or screen presentations. Verify manually")
    repeated = repeated_warnings(views) if flags >= 2 else {}
    if repeated:
        parts.append(f"Repeated warnings across checkpoints for {len(repeated)} candidates")
    for status, text in (("Unavailable", "screening unavailable"), ("Partial", "screening incomplete"),
                         ("Insufficient detail", "insufficient detail for screening")):
        count = statuses.count(status)
        if count:
            parts.append(f"{count} {'view' if count == 1 else 'views'} with {text}")
    return " · ".join(parts)
