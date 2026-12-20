"""Local facial expression classification. No identity, attendance or history inputs."""
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort
from core.performance import session_options
from insightface.utils.face_align import norm_crop

MODEL = Path(__file__).resolve().parents[1] / "models" / "expression" / "facial_expression_recognition_mobilefacenet_2022july.onnx"
LABELS = ("Angry", "Disgust", "Fearful", "Happy", "Neutral", "Sad", "Surprised")


@dataclass
class ExpressionSummary:
    counts: Counter
    detected: int

    @property
    def label(self):
        top = self.counts.most_common(2)
        if not top:
            return "Uncertain" if self.detected else "No face detected"
        if len(top) > 1 and top[0][1] == top[1][1]:
            return "Mixed"
        return top[0][0]

    @property
    def detail(self):
        if not self.detected:
            return "Waiting for a clear face"
        results = [f"{key} {count}" for key, count in self.counts.most_common()]
        skipped = self.detected - sum(self.counts.values())
        if skipped:
            results.append(f"Uncertain {skipped}")
        return "   /   ".join(results)


class EmotionDetection:
    def __init__(self, engine, model=MODEL):
        self.engine = engine
        self.model = model
        self.session = None

    def load(self):
        if self.session is None:
            options = session_options(auxiliary=True)
            self.session = ort.InferenceSession(str(self.model), sess_options=options,
                                                providers=["CPUExecutionProvider"])

    def classify(self, aligned):
        self.load()
        # OpenCV Zoo MobileFaceNet expects RGB, 112x112, scaled to [-1, 1].
        blob = cv2.dnn.blobFromImage(aligned, 1.0 / 127.5, (112, 112),
                                     (127.5, 127.5, 127.5), swapRB=True)
        output = self.session.run(None, {self.session.get_inputs()[0].name: blob})[0].reshape(-1)
        if output.shape != (7,) or not np.isfinite(output).all():
            raise ValueError("Invalid facial expression model output")
        probabilities = np.exp(output - output.max())
        probabilities /= probabilities.sum()
        best = int(probabilities.argmax())
        return LABELS[best], float(probabilities[best])

    def analyze(self, frames):
        counts = Counter()
        detected = 0
        self.load()
        for frame in frames:
            if frame is None or not frame.size:
                continue
            # Only reuse the face detector. No gallery lookup or student association.
            with self.engine.lock:
                boxes, landmarks = self.engine.app.det_model.detect(frame, threshold=.6, max_num=0)
            detected += len(boxes)
            if landmarks is None:
                continue
            for box, points in zip(boxes, landmarks):
                x1, y1, x2, y2 = box[:4]
                if min(x2-x1, y2-y1) < 48 or not np.isfinite(points).all():
                    continue
                aligned = norm_crop(frame, landmark=points)
                gray = cv2.cvtColor(aligned, cv2.COLOR_BGR2GRAY)
                if cv2.Laplacian(gray, cv2.CV_64F).var() < 20:
                    continue
                label, score = self.classify(aligned)
                if score >= .55:
                    counts[label] += 1
        return ExpressionSummary(counts, detected)
