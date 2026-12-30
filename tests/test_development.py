"""Offline tests. Use only synthetic data and temporary databases."""
import sys
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import cv2
from docx import Document
import numpy as np
from openpyxl import Workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from core.attendance import Capture, Detection, Lecture, Policy, calibrate
from core.cameras import detect, parse_sources, parse_zones
from core.history import History
from core.registry import Registry, Student, read_students, validate_sample
from core.database import FaceDatabase
from report_generator import ReportGenerator


class DevelopmentTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.registry = Registry(self.root / "students.sqlite")
        self.student = Student.create("01", "Same Name", "A")
        self.other = Student.create("01", "Same Name", "B")
        self.vector = np.eye(1, 512, dtype=np.float32)[0]
        self.image = cv2.imencode(".jpg", np.zeros((100, 100, 3), np.uint8))[1].tobytes()
        self.samples = [(self.image, self.vector)] * 5
        self.lecture = Lecture("Networks_Lab", ("A01", "B01"), Policy(), "09:00",
                               labels={"A01": self.student.label, "B01": self.other.label})

    def test_excel_import_is_repeatable_and_preserves_text_roll(self):
        book = Workbook()
        book.active.append(["Division", "Roll No.", "Full Name"])
        book.active.append(["A", "01", "Same Name"])
        book.active.append(["B", "01", "Same Name"])
        file = self.root / "register.xlsx"
        book.save(file)
        students = read_students(file)
        self.assertEqual(self.registry.register(students), 2)
        self.assertEqual(self.registry.register(students), 0)
        self.assertEqual(self.registry.students()[students[0].student_id], self.student)

    def test_failed_import_rolls_back(self):
        self.registry.register([self.student])
        conflict = Student.create("01", "Different", "A")
        with self.assertRaises(ValueError):
            self.registry.register([self.other, conflict])
        self.assertEqual(list(self.registry.students()), [self.student.student_id])

    def test_duplicate_csv(self):
        path = self.root / "register.csv"
        path.write_text("Name,Division,Roll\nOne,A,1\nTwo,a,1\n")
        with self.assertRaises(ValueError):
            read_students(path)

    def test_reject_duplicate_and_mismatched_faces(self):
        db = FaceDatabase(self.root / "old.pkl")
        for probe in [self.vector, np.roll(self.vector, 1)]:
            with self.assertRaises(ValueError):
                validate_sample(probe, [self.vector], db, Policy())
        db.add_embedding("other", self.vector)
        with self.assertRaises(ValueError):
            validate_sample(self.vector, [], db, Policy())

    def test_atomic_enrollment_and_reset(self):
        with self.assertRaises(ValueError):
            self.registry.enroll(self.student, self.samples[:-1] + [(b"", self.vector)])
        self.assertFalse(self.registry.students())
        self.registry.enroll(self.student, self.samples)
        with self.assertRaises(ValueError):
            self.registry.enroll(self.student, self.samples)
        self.registry.approve(self.student.student_id, self.vector)
        with self.assertRaisesRegex(ValueError, "three permanent"):
            self.registry.approve(self.student.student_id, np.roll(self.vector, 1))
        np.testing.assert_array_equal(self.registry.gallery()[1][self.student.student_id][0], self.vector)
        replacement = .8*self.vector + .6*np.roll(self.vector, 1)
        self.registry.approve(self.student.student_id, replacement)
        np.testing.assert_allclose(self.registry.gallery()[1][self.student.student_id][0], replacement)
        self.assertEqual(len(self.registry.gallery()[1][self.student.student_id]), 1)
        self.registry.reset(self.student.student_id)
        originals, updates = self.registry.gallery()
        self.assertFalse(updates)
        self.assertEqual(len(originals[self.student.student_id]), 5)
        self.assertEqual(self.registry.reference(self.student.student_id), self.image)
        self.registry.remove(self.student.student_id)
        self.assertIsNone(self.registry.reference(self.student.student_id))

    def test_camera_sources_and_zones(self):
        self.assertEqual(parse_sources("0\nrtsp://example.invalid/live"), [0, "rtsp://example.invalid/live"])
        self.assertEqual(parse_zones("1,0,0,60,50", 2), {1: [(0,0,60,50)]})
        for bad in ["1,60,0,51,50", "0,0,0,60,50", "3,0,0,60,50"]:
            with self.assertRaises(ValueError):
                parse_zones(bad, 2)
        with self.assertRaises(ValueError):
            parse_sources("0\n0")

    def test_tile_coordinates_and_duplicate_suppression(self):
        image = np.zeros((400, 400, 3), np.uint8)
        def faces(frame):
            left = 210 if frame.shape[1] == 400 else 10
            return [SimpleNamespace(bbox=np.array([left,20,left+70,90]), det_score=.9)]
        found = detect(SimpleNamespace(get=faces), image, True, [(50,0,50,100)])
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].bbox[0], 210)

    def test_camera_aggregation(self):
        for camera in (1, 2):
            face = Detection((1,2,80,90), "A01", .56, "probable")
            self.lecture.captures.append(Capture("09:01", [face], self.image, camera, 1))
        self.assertEqual(self.lecture.counts()["A01"], 1)
        self.assertEqual(self.lecture.results()["A01"], "Review")
        self.lecture.captures.append(Capture("09:11", [face], self.image, 2, 2))
        self.assertEqual(self.lecture.results()["A01"], "Present")

    def test_report_history_retention(self):
        face = Detection((1,2,80,90), "A01", .57, "probable")
        self.lecture.captures.append(Capture("09:01", [face], self.image))
        directory = self.root / "reports"
        with patch("report_generator.REPORTS_DIR", directory):
            paths = ReportGenerator().lecture_report(self.lecture, "10:00")
        document = Document(paths[0])
        self.assertEqual(len(document.inline_shapes), 1)
        self.assertIn("A / 01", document.tables[0].cell(1, 0).text)
        self.assertFalse(any(path.endswith(".csv") for path in paths))
        history = History(directory)
        self.assertEqual(history.dashboard()[0], (0,1,1))
        self.assertEqual(len(history.month(self.lecture.day[:7])), 2)
        self.assertFalse(history.month("2000-01"))
        self.assertEqual(history.purge(), (0, []))
        with history.connect() as db:
            db.execute("UPDATE lectures SET recorded=?", ((datetime.now()-timedelta(days=16)).isoformat(),))
        self.assertEqual(history.purge(), (2, []))
        self.assertTrue(Path(paths[1]).exists())
        self.assertEqual(history.dashboard()[0], (0,1,1))

    def test_protected_storage_roundtrip(self):
        from settings_manager import SettingsManager
        path = self.root / "settings.json"
        with patch("settings_manager.SETTINGS_FILE", path):
            settings = SettingsManager()
            settings.update({"sources": "rtsp://example.invalid/video", "sender_password": "test-value"})
            self.assertNotIn("test-value", path.read_text())
            self.assertNotIn("rtsp://", path.read_text())
            reopened = SettingsManager()
            self.assertEqual(reopened.get("sender_password"), "test-value")
            with patch.object(reopened, "save_settings", side_effect=OSError("Disk full")):
                with self.assertRaises(OSError):
                    reopened.set("sender_password", "bad")
            self.assertEqual(reopened.get("sender_password"), "test-value")
            self.assertEqual(SettingsManager().get("sender_password"), "test-value")
        self.registry.enroll(self.student, self.samples)
        with self.registry.connect() as db:
            image, vector = db.execute("SELECT image,vector FROM originals LIMIT 1").fetchone()
        self.assertNotEqual(image, self.image)
        self.assertNotEqual(vector, self.vector.tobytes())
        reopened = Registry(self.registry.path)
        self.assertEqual(reopened.reference(self.student.student_id), self.image)
        np.testing.assert_allclose(reopened.gallery()[0][self.student.student_id][0], self.vector)

    def test_batch_ranking_restricts_candidates(self):
        db = FaceDatabase(self.root / "test.pkl")
        db.add_embedding("outside", self.vector)
        db.add_embedding("A", np.roll(self.vector, 1))
        for n in range(5):
            db.add_embedding("B", np.roll(self.vector, n + 2))
        ranked = db.rank_batch([self.vector, np.roll(self.vector, 1)], ("B", "A"))
        self.assertEqual({key for key, score in ranked[0]}, {"A", "B"})
        self.assertEqual(ranked[1][0], ("A", 1.0))
        self.assertEqual(db.best_match(self.vector, roster=[]), [])

    def test_adaptive_observations_require_two_checkpoints(self):
        face = Detection((1, 2, 80, 90), "A01", .4, "adaptive")
        self.lecture.captures.append(Capture("09:10", [face], self.image, 1, 1))
        self.assertEqual(self.lecture.results()["A01"], "Review")
        self.lecture.captures.append(Capture("09:20", [face], self.image, 1, 2))
        self.assertEqual(self.lecture.results()["A01"], "Present")

    def test_rollback_partial_report(self):
        self.lecture.captures.append(Capture("09:00", [], self.image))
        directory = self.root / "reports"
        with patch("report_generator.REPORTS_DIR", directory), patch.object(
                History, "save", side_effect=OSError("Disk full")):
            with self.assertRaises(OSError):
                ReportGenerator().lecture_report(self.lecture, "10:00")
        self.assertEqual([p for p in directory.rglob("*") if p.is_file()], [])

    def test_evaluation_requires_independent_labels(self):
        import csv
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
        from evaluate import export, evaluate
        directory = self.root / "reports"
        directory.mkdir()
        history = History(directory)
        face = Detection((0, 0, 80, 80), "A01", .8, "strong")
        self.lecture.captures.append(Capture("09:01", [face], self.image))
        history.save("demo", self.lecture, "10:00", datetime.now())
        path = self.root / "trial.csv"
        self.assertEqual(export(self.root, path, None), 2)
        with self.assertRaises(ValueError):
            evaluate(path)
        with path.open(encoding="utf-8-sig") as source:
            rows = list(csv.reader(source))
        rows[1][-1] = "Absent"
        rows[2][-1] = "Present"
        with path.open("w", newline="") as target:
            csv.writer(target).writerows(rows)
        scores = evaluate(path)
        self.assertEqual(scores["absent", "Present"], 1)
        self.assertEqual(scores["present", "Not detected"], 1)
        with self.assertRaises(FileExistsError):
            export(self.root, path, None)

    def test_calibration(self):
        file = self.root / "scores.csv"
        file.write_text("label,score\ngenuine,0.60\nimpostor,0.31\n")
        self.assertEqual(calibrate(file), .6)
        file.write_text("label,score\ngenuine,0.60\n")
        with self.assertRaises(ValueError):
            calibrate(file)


if __name__ == "__main__":
    unittest.main()
