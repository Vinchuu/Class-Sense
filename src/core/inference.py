"""Bounded CPU inference for the two local InsightFace 0.2.1 models."""
from collections import namedtuple
from itertools import islice

import cv2
import numpy as np
import onnxruntime as ort
from core.performance import LIGHT, THREADS, session_options
from insightface.app import FaceAnalysis
from insightface.model_zoo.arcface_onnx import ArcFaceONNX
from insightface.model_zoo.scrfd import SCRFD
from insightface.app.face_analysis import Face
from insightface.utils.face_align import arcface_src
from skimage.transform import SimilarityTransform


def norm_crop(img, landmark):
    """Align to the single 112px ArcFace template used by the bundled models."""
    if np.shape(landmark) != (5, 2) or not np.isfinite(landmark).all():
        raise ValueError("Expected five finite landmark pairs.")
    transform = SimilarityTransform.from_estimate(landmark, arcface_src[0])
    if not transform or not np.isfinite(transform.params).all():
        raise ValueError("Cannot align these face landmarks.")
    return cv2.warpAffine(img, transform.params[:2], (112, 112), borderValue=0.0)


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


    def get(self, img, max_num=0):
        """Use the same alignment in single-image trials and live capture."""
        boxes, points = self.det_model.detect(img, threshold=self.det_thresh, max_num=max_num)
        model = self.models["recognition"]
        faces = []
        for index, box in enumerate(boxes):
            vector = model.get_feat(norm_crop(img, points[index])).flatten()
            length = np.linalg.norm(vector)
            if not np.isfinite(length) or length == 0:
                raise ValueError("Invalid face embedding.")
            faces.append(Face(bbox=box[:4], kps=points[index], det_score=box[4],
                              embedding=vector, embedding_norm=length, normed_embedding=vector/length,
                              gender=None, age=None))
        return faces


class Regions:
    """Run SCRFD only, leaving duplicate suppression to the camera pipeline."""
    def __init__(self, app):
        self.app = app
        self.detail_ms = 0.
        self.detail_tiles = 0
        self.detail_ids = set()

    def get(self, frame):
        boxes, points = self.app.det_model.detect(frame, threshold=self.app.det_thresh, max_num=0)
        return [Region(box[:4], None if points is None else points[i], box[4])
                for i, box in enumerate(boxes)]


def embeddings(model, frame, regions):
    """Limit temporary activation memory independently of classroom size."""
    return embed_crops(model, (norm_crop(frame, landmark=face.kps) for face in regions))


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
    source = iter(aligned)
    while crops := list(islice(source, limit)):
        blob = cv2.dnn.blobFromImages(crops, 1.0 / model.input_std, model.input_size,
                                      (model.input_mean,) * 3, swapRB=True)
        output = model.session.run(model.output_names, {model.input_name: blob})[0]
        if output.shape != (len(crops), 512) or not np.isfinite(output).all():
            raise ValueError("Invalid ArcFace output")
        vectors.extend(output)
        del blob, crops
    return vectors
