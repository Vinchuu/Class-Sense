"""Offline tests for expression classification and tiled camera detection."""
from collections import Counter, namedtuple
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock
import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from emotion_detection import EmotionDetection, ExpressionSummary, LABELS
from core.cameras import detect


class ExpressionTests(unittest.TestCase):
    def test_uncertain_and_empty(self):
        self.assertEqual(ExpressionSummary(Counter(), 0).label, "No face detected")
        self.assertEqual(ExpressionSummary(Counter(), 1).label, "Uncertain")

    def test_tie(self):
        summary = ExpressionSummary(Counter(Happy=2, Neutral=2), 5)
        self.assertEqual(summary.label, "Mixed")
        self.assertIn("Uncertain 1", summary.detail)

    def test_animations(self):
        folder = Path(__file__).resolve().parents[1] / "assets" / "expressions"
        for label in (*LABELS, "Mixed"):
            with Image.open(folder / (label + ".gif")) as gif:
                self.assertGreater(gif.n_frames, 1)
                gif.seek(gif.n_frames - 1)
                gif.load()

    def test_model_inference(self):
        label, confidence = EmotionDetection(None).classify(np.zeros((112,112,3), np.uint8))
        self.assertIn(label, LABELS)
        self.assertTrue(0 < confidence <= 1)

    def test_tile_offsets_for_immutable_face(self):
        face = namedtuple("Face", "bbox kps det_score")(
            np.array([1,2,30,31]), np.array([[5,10]]), .9)
        model = Mock()
        model.get.side_effect = [[], [face]]
        found = detect(model, np.zeros((100,200,3), np.uint8), True, [(50,40,50,60)])
        np.testing.assert_array_equal(found[0].bbox, [101,42,130,71])
        np.testing.assert_array_equal(found[0].kps, [[105,50]])
