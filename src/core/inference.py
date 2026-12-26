"""Bounded CPU inference for the two local InsightFace 0.2.1 models."""
from collections import namedtuple

import cv2
import numpy as np
import onnxruntime as ort
from core.performance import LIGHT, THREADS, session_options
from insightface.app import FaceAnalysis
from insightface.model_zoo.arcface_onnx import ArcFaceONNX
from insightface.model_zoo.scrfd import SCRFD
from insightface.utils.face_align import norm_crop

Region = namedtuple("Region", "bbox kps det_score")


class LocalAnalysis(FaceAnalysis):
    def __init__(self, folder):
        options = session_options()
        if LIGHT:
            cv2.setNumThreads(THREADS)

        def load(cls, filename):
            path = str(folder / filename)
            session = ort.InferenceSession(path, options, providers=["CPUExecutionProvider"])
            return cls(model_file=path, session=session)

        self.det_model = load(SCRFD, "det_10g.onnx")
        self.models = {"detection": self.det_model,
                       "recognition": load(ArcFaceONNX, "w600k_r50.onnx")}


class Regions:
    """Run SCRFD only, leaving duplicate suppression to the camera pipeline."""
    def __init__(self, app):
        self.app = app

    def get(self, frame):
        boxes, points = self.app.det_model.detect(frame, threshold=self.app.det_thresh, max_num=0)
        return [Region(box[:4], None if points is None else points[i], box[4])
                for i, box in enumerate(boxes)]


def embeddings(model, frame, regions):
    """Limit temporary activation memory independently of classroom size."""
    return embed_crops(model, [norm_crop(frame, landmark=face.kps) for face in regions])


def embedding_limit(batch, light, threads):
    if isinstance(batch, int):
        return 1
    if light:
        return 2
    return 6 if threads >= 8 else 4


def embed_crops(model, aligned):
    """Run the same ArcFace preprocessing for training and classroom inference."""
    batch = model.session.get_inputs()[0].shape[0]
    limit = embedding_limit(batch, LIGHT, THREADS)
    vectors = []
    for offset in range(0, len(aligned), limit):
        crops = aligned[offset:offset+limit]
        blob = cv2.dnn.blobFromImages(crops, 1.0 / model.input_std, model.input_size,
                                      (model.input_mean,) * 3, swapRB=True)
        output = model.session.run(model.output_names, {model.input_name: blob})[0]
        if output.shape != (len(crops), 512) or not np.isfinite(output).all():
            raise ValueError("Invalid ArcFace output")
        vectors.extend(output)
    return vectors
