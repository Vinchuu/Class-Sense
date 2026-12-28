"""Check the local alignment path against the previous bundled implementation."""
from pathlib import Path
import sys
import warnings
import unittest
import numpy as np
from unittest.mock import patch
from skimage import data
from skimage.transform import SimilarityTransform

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from core.inference import LocalAnalysis, norm_crop
from insightface.utils import face_align
from insightface.app import FaceAnalysis


class AlignmentTests(unittest.TestCase):
    def test_invalid_landmarks(self):
        for points in [None, np.zeros((5, 2)), np.full((5, 2), np.nan)]:
            with self.assertRaises(ValueError):
                norm_crop(data.astronaut(), points)

    @unittest.skipUnless(hasattr(SimilarityTransform, "estimate"), "Old API removed")
    def test_crop_parity(self):
        image = data.astronaut()
        random = np.random.default_rng(11)
        for i in range(32):
            points = face_align.arcface_src[0] + random.normal(size=(5, 2)).astype(np.float32)*3 + 50
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", FutureWarning)
                old = face_align.norm_crop(image, points)
            with warnings.catch_warnings():
                warnings.simplefilter("error", FutureWarning)
                np.testing.assert_array_equal(norm_crop(image, points), old)

    def test_single_image_embedding(self):
        models = Path(__file__).resolve().parents[1]/"models"/"buffalo_l"
        if not (models/"w600k_r50.onnx").is_file():
            self.skipTest("Local recognition models unavailable")
        app = LocalAnalysis(models)
        app.prepare(ctx_id=-1, det_size=(640, 640))
        image = data.astronaut()[:, :, ::-1].copy()
        with warnings.catch_warnings(), patch.object(face_align, "norm_crop", side_effect=AssertionError):
            warnings.simplefilter("error", FutureWarning)
            current = app.get(image)[0]
        self.assertAlmostEqual(float(np.linalg.norm(current.normed_embedding)), 1, places=5)
        if hasattr(SimilarityTransform, "estimate"):
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", FutureWarning)
                previous = FaceAnalysis.get(app, image)[0]
            np.testing.assert_array_equal(current.embedding, previous.embedding)
