"""Paired image measurements use deterministic pixels and isolated counts."""
from pathlib import Path
from types import SimpleNamespace
import sys
import unittest
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from core.image_trials import WIDTHS, TRANSFORMS, MODES, measure, views, validate, overlap
from core.attendance import Detection


class ImageTrials(unittest.TestCase):
    def test_speed_requires_unique_pairs_on_same_pixels(self):
        from core.image_trials import speed_comparison
        row = dict(target_px="16", transform="Blur", mode="Fast", processing_ms="25", frame_sha256="a"*64)
        other = dict(row, mode="Balanced", processing_ms="36")
        self.assertEqual(speed_comparison([other, row]), (1, 25, 36, 11))
        for invalid in ([row], [row, other, row], [row, dict(other, frame_sha256="b"*64)],
                        [row, dict(other, processing_ms="nan")], [row, dict(other, processing_ms=0)]):
            self.assertIsNone(speed_comparison(invalid))

    def setUp(self):
        self.photo = np.random.default_rng(81).integers(0, 256, (512, 512, 3), dtype=np.uint8)
        self.box = (180, 85, 270, 190)

    def test_dimensions_center_and_repeatability(self):
        before = self.photo.copy()
        rows = list(views(self.photo, self.box))
        self.assertEqual(len(rows), len(WIDTHS)*len(TRANSFORMS))
        for (width, transform, box, frame), repeated in zip(rows, views(self.photo, self.box), strict=True):
            self.assertEqual(frame.shape, self.photo.shape)
            self.assertAlmostEqual(box[2]-box[0], width, delta=.1)
            for axis in (0, 1):
                self.assertLessEqual(abs(box[axis]+box[axis+2]-self.box[axis]-self.box[axis+2]), 1)
            self.assertTrue(np.array_equal(frame, repeated[3]))
            self.assertFalse(np.shares_memory(frame, self.photo))
        np.testing.assert_array_equal(before, self.photo)

    def test_filtering_does_not_count_a_bystander(self):
        other = Detection((0, 0, 12, 12), "fixture", 0.98, "strong")
        view = SimpleNamespace(detections=[other])
        def observed():
            row = measure(view, 88, "Clear", self.box, self.photo)
            return row["target_detected"], row["target_embedded"], row["detected_px"]
        self.assertEqual(observed(), (0, 0, None))
        face = Detection(self.box, None, 0, "poor quality")
        view.detections.append(face)
        self.assertEqual(observed(), (1, 0, 90))
        face.decision = "unknown"
        self.assertEqual(observed(), (1, 1, 90))
        self.assertEqual(overlap(self.box, self.box), 1)
        self.assertEqual(overlap(self.box, other.box), 0)

    def test_pair_checks(self):
        rows = []
        for target, label, projected, frame in views(self.photo, self.box):
            for mode in MODES:
                row = measure(SimpleNamespace(detections=[]), target, label, projected, frame)
                rows.append(dict(row, mode=mode, detections=0, usable=0, processing_ms=1))
        validate(rows)
        for replacement in (rows[1], dict(rows[0], target_embedded=1),
                            dict(rows[0], frame_sha256="changed"), dict(rows[0], gain=4),
                            dict(rows[0], processing_ms=float("nan"))):
            with self.assertRaises(ValueError):
                validate([replacement, *rows[1:]])
        with self.assertRaises(ValueError):
            validate(rows[:-1])

    def test_invalid_reference_bounds(self):
        for box in ((0, 0, 0, 10), (2, 1, 550, 20), (20, 25, 21, 26)):
            with self.assertRaises(ValueError):
                list(views(self.photo, box))
