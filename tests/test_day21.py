import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

import cv2
import numpy as np
from docx import Document

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"src"))
from core.attendance import Lecture, Policy, Detection, Capture
from core.presentation import PresentationCheck
from report_generator import ReportGenerator


class Day21(TestCase):
    def test_partial_failure_and_retry(self):
        check = PresentationCheck()
        image = np.zeros((120,120,3), np.uint8)
        faces = [Detection((0,0,100,100), name, .9, "strong") for name in "ab"]
        session = Mock()
        session.get_inputs.return_value = [Mock()]
        session.run.side_effect = [[np.array([.05,.95])], [np.array([np.nan,0])],
                                   [np.array([.9,.1])], [np.array([.9,.1])]]
        with patch("core.presentation.ort.InferenceSession", return_value=session), \
             patch("core.presentation.monotonic", side_effect=[10,10,11,40]):
            with self.assertLogs(level="ERROR"):
                self.assertEqual(check.check(image, faces), "Partial")
            self.assertTrue(faces[0].flagged)
            self.assertEqual(check.check(image, faces), "Unavailable")
            self.assertTrue(all(f.spoof is None for f in faces))
            self.assertEqual(check.check(image, faces), "Checked")

    def test_teacher_receives_warning_in_both_formats(self):
        image = cv2.imencode(".jpg", np.zeros((120,120,3), np.uint8))[1].tobytes()
        trial = Lecture("Demo", ("a",), Policy(), "09:00", live=True)
        for i, status in enumerate(("Checked","Unavailable","Partial","Checked"), 1):
            face = Detection((0,0,100,100), "a", .9, "strong", spoof=.97 if i == 1 else None)
            trial.captures.append(Capture("09:01", [face], image, 1, i, {"screening":status}))
        with TemporaryDirectory() as work, patch("report_generator.REPORTS_DIR", Path(work)):
            doc, txt = ReportGenerator().lecture_report(trial, "10:00")
            for text in (Path(txt).read_text(encoding="utf8"), " ".join(p.text for p in Document(doc).paragraphs)):
                self.assertIn("possible photo", text)
                self.assertIn("screening unavailable", text)
                self.assertIn("screening incomplete", text)
        self.assertEqual(trial.results()["a"], "Present")

    def test_spare_photo_slot_preserves_a_warning(self):
        from core.report_links import select_photos
        trial = Lecture("Demo", ("a",), Policy(), "09:00")
        for i in range(4):
            face = Detection((), "a", .9, "strong", spoof=.99 if i == 3 else None)
            trial.captures.append(Capture("", [face], None))
        self.assertEqual(select_photos(trial), [1, 2, 4])
        trial.captures[-1].detections[0].spoof = None
        self.assertEqual(select_photos(trial), [1, 2])

    def test_four_shift_reconstruction_is_repeatable(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
        from reconstruction import variants
        crop = np.random.default_rng(41).integers(0,256,(112,112,3),dtype=np.uint8)
        outputs = list(variants(crop, 16))
        self.assertEqual(len(outputs), 5)
        self.assertTrue(all(v.shape == crop.shape for v in outputs))
        np.testing.assert_array_equal(outputs[-1], list(variants(crop,16))[-1])
