"""Passive photo/screen risk for faculty review. No attendance decision here."""
import logging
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
        self.failed = False

    def check(self, frame, detections):
        if self.failed:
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
                        or abs(float(scores.sum()) - 1) > .001 or scores.min() < 0):
                    raise ValueError("Unexpected presentation model output")
                face.spoof = float(scores[1])
        except Exception:
            logging.exception("Photo screening unavailable")
            self.failed = True
            return "Unavailable"
        return "Checked" if any(f.spoof is not None for f in detections) else "Insufficient detail"
