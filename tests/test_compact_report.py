"""Compact exports keep full decisions and preserve camera view identity."""
from datetime import datetime, timedelta
from io import BytesIO
from itertools import combinations
from random import Random
from pathlib import Path
import sys
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from docx import Document
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from core.attendance import Capture, Detection, Lecture, Policy
from core.history import History
from core.protection import PREFIX
from core.report_links import select_photos
from report_generator import ReportGenerator
from tabs.insights import evidence_picture


class CompactReportTests(unittest.TestCase):
    def setUp(self):
        self.lecture = Lecture("Trial", tuple("ABCDEFGH"), Policy(), "09:00")
        for i, names in enumerate(("AB", "ABCDE", "ABC", "FG", "H", "ABCDE"), 1):
            img = BytesIO()
            Image.new("RGB", (120+i, 100), "#E6BF87").save(img, "JPEG")
            faces = [Detection((1, 2, 4, 8), key, .8, "strong") for key in names]
            self.lecture.captures.append(Capture("09:00", faces, img.getvalue(), 1, i))

    def test_report_prefers_clear_seats_over_a_sharp_background(self):
        first, other = self.lecture.captures[1], self.lecture.captures[5]
        first.metrics.update(detail=100, region_quality={"A1": {"seen":5, "usable":4}})
        other.metrics.update(detail=60, region_quality={"C1": {"seen":5, "usable":5}})
        self.assertEqual(select_photos(self.lecture), [6, 4, 5])
        first.metrics["region_quality"]["A1"].update(usable=5, dark=2)
        self.assertEqual(select_photos(self.lecture), [6, 4, 5])
        other.detections.pop()
        self.assertEqual(select_photos(self.lecture), [2, 4, 5])

    def test_overlap_deduplicates_by_camera_and_checkpoint(self):
        views = self.lecture.captures
        for v, camera in zip(views, (1, 2, 3, 1)):
            v.camera, v.checkpoint = camera, 1
        views[0].detections *= 2
        views[1].detections[2].decision = "review"
        # A and B on three cameras, C on one, D E F G on one each.
        before = self.lecture.assess()
        self.assertEqual(list(self.lecture.camera_overlap().values()),
                         [dict(unique=7, shared=2, redundant=4)])
        self.assertEqual(self.lecture.assess(), before)

    def test_maximizes_new_students_not_raw_face_count(self):
        self.lecture.captures[0].detections.extend([Detection((), None, 0, "unknown")]*30)
        self.assertEqual(select_photos(self.lecture), [2, 4, 5])
        self.lecture.captures[4].detections = []
        self.assertEqual(select_photos(self.lecture), [2, 4])

    def test_complementary_views_cover_every_student_in_three_photos(self):
        self.lecture.roster = tuple("ABCDEFGHIJKL")
        self.lecture.captures = self.lecture.captures[:4]
        for view, names in zip(self.lecture.captures, ("ABCDEF", "GHIJ", "GHK", "IJL")):
            view.detections = [Detection((1, 2, 4, 8), k, .8, "strong") for k in names]
        before = self.lecture.assess()
        self.assertEqual(select_photos(self.lecture), [1, 3, 4])
        with TemporaryDirectory() as folder:
            directory = Path(folder) / "reports"
            history = History(directory)
            history.checkpoint(self.lecture, self.lecture.captures, [])
            recovered = history.recover(self.lecture.draft_id, release_images=True)
            self.assertTrue(all(view.image is None for view in recovered.captures))
            with patch("report_generator.REPORTS_DIR", directory):
                path, _ = ReportGenerator().lecture_report(recovered, "10:00")
            doc = Document(path)
            self.assertEqual(len(doc.inline_shapes), 3)
            self.assertEqual(len(doc.tables[0].rows), 13)
            self.assertTrue(all(row.cells[3].text != "In app" for row in doc.tables[0].rows[1:]))
            self.assertEqual([v["report_photo"] for v in history.views(Path(path).stem)],
                             [1, None, 2, 3])
            self.assertEqual(recovered.assess(), before)
            self.assertEqual([v.image_bytes() for v in recovered.captures],
                             [v.image for v in self.lecture.captures])

    def test_best_match_and_review_coverage_for_fixed_overview(self):
        rng = Random(11)
        for _ in range(100):
            for view in self.lecture.captures:
                view.detections = [Detection((), key, .7, rng.choice(("strong", "review")))
                                   for key in self.lecture.roster if rng.random() < .45]
            def coverage(indices):
                faces = [f for i in indices for f in self.lecture.captures[i].detections]
                return (len({f.student for f in faces if f.decision == "strong"}),
                        len({f.student for f in faces}))
            selected = [i-1 for i in select_photos(self.lecture)]
            others = set(range(len(self.lecture.captures))) - {selected[0]}
            expected = max(coverage((selected[0], a, b)) for a, b in combinations(others, 2))
            self.assertEqual(coverage(selected), expected)
            self.assertEqual(len(set(selected)), len(selected))
            self.assertIn(len(selected), (2, 3))

    def test_failed_local_photo_transfer_can_retry_without_losing_evidence(self):
        with TemporaryDirectory() as folder:
            directory = Path(folder) / "reports"
            history = History(directory)
            history.checkpoint(self.lecture, self.lecture.captures, [])
            recovered = history.recover(self.lecture.draft_id, release_images=True)
            expected = [v.image for v in self.lecture.captures]
            with history.connect() as db:
                db.execute("""CREATE TRIGGER failed BEFORE INSERT ON local_photos
                              BEGIN SELECT RAISE(ABORT, 'write failed'); END""")
            with patch("report_generator.REPORTS_DIR", directory):
                with self.assertRaises(sqlite3.IntegrityError):
                    ReportGenerator().lecture_report(recovered, "10:00")
                self.assertEqual(history.unfinished_count(), 1)
                self.assertFalse(history.sessions())
                self.assertEqual([v.image_bytes() for v in recovered.captures], expected)
                with history.connect() as db:
                    db.execute("DROP TRIGGER failed")
                ReportGenerator().lecture_report(recovered, "10:00")
            self.assertEqual(history.unfinished_count(), 0)
            self.assertEqual(len(history.sessions()), 1)
            self.assertEqual(len(list(directory.glob("*.docx"))), 1)
            self.assertEqual([v.image_bytes() for v in recovered.captures], expected)

    def test_changed_draft_with_same_count_rolls_back_export(self):
        with TemporaryDirectory() as folder:
            directory = Path(folder) / "reports"
            history = History(directory)
            history.checkpoint(self.lecture, self.lecture.captures, [])
            recovered = history.recover(self.lecture.draft_id, release_images=True)
            with history.connect() as db:
                db.execute("UPDATE draft_views SET image=(SELECT image FROM draft_views "
                           "WHERE checkpoint=2) WHERE checkpoint=1")
            with patch("report_generator.REPORTS_DIR", directory), self.assertRaisesRegex(
                    ValueError, "checkpoints changed"):
                ReportGenerator().lecture_report(recovered, "10:00")
            self.assertEqual(history.unfinished_count(), 1)
            self.assertFalse(history.sessions())
            self.assertFalse([p for p in directory.rglob("*") if p.is_file()])

    def test_expiry_after_opening_blocks_photo_and_export(self):
        with TemporaryDirectory() as folder:
            directory = Path(folder) / "reports"
            history = History(directory)
            history.checkpoint(self.lecture, self.lecture.captures, [], release_images=True)
            recovered = history.recover(self.lecture.draft_id)
            with history.connect() as db:
                db.execute("UPDATE drafts SET created='2000-01-01'")
            with self.assertRaises(ValueError):
                self.lecture.captures[0].image_bytes()
            with patch("report_generator.REPORTS_DIR", directory), self.assertRaisesRegex(
                    ValueError, "expired"):
                ReportGenerator().lecture_report(recovered, "10:00")
            self.assertFalse(history.sessions())
            self.assertFalse([p for p in directory.rglob("*") if p.is_file()])

    def test_photo_quality_breaks_ties_without_losing_coverage(self):
        duplicate = self.lecture.captures[5]
        duplicate.metrics.update(stability=.91, detail=86)
        self.assertEqual(select_photos(self.lecture), [6, 4, 5])
        duplicate.detections[0].spoof = .91
        self.assertEqual(select_photos(self.lecture), [2, 4, 5])
        duplicate.detections[0].spoof = None
        duplicate.metrics["warnings"] = ["Low light"]
        self.assertEqual(select_photos(self.lecture), [2, 4, 5])
        self.lecture.captures[0].metrics.update(stability=.99, detail=99)
        self.assertEqual(select_photos(self.lecture), [2, 4, 5])

    def test_scene_warning_keeps_status_and_compact_photo_limit(self):
        before = self.lecture.results()
        self.lecture.captures[-1].metrics.update(similar_point=2, warnings=["Low scene change"])
        with TemporaryDirectory() as folder:
            directory = Path(folder) / "reports"
            with patch("report_generator.REPORTS_DIR", directory):
                path, text = ReportGenerator().lecture_report(self.lecture, "10:00")
            doc = Document(path)
            self.assertEqual(len(doc.inline_shapes), 3)
            self.assertTrue(any("Views with low scene change 1" in p.text for p in doc.paragraphs))
            self.assertIn("Compare checkpoints 2 and 6", Path(text).read_text(encoding="utf8"))
            self.assertEqual(History(directory).views(Path(path).stem)[-1]["similar_point"], 2)
        self.assertEqual(self.lecture.results(), before)

    def test_keep_omitted_student_and_all_views_until_expiry(self):
        self.lecture.captures[3].detections.pop()
        self.lecture.captures[5].detections = [Detection((), "G", .8, "strong")]
        with TemporaryDirectory() as folder:
            directory = Path(folder) / "reports"
            with patch("report_generator.REPORTS_DIR", directory):
                path, text = ReportGenerator().lecture_report(self.lecture, "10:00")
            doc = Document(path)
            self.assertEqual(len(doc.inline_shapes), 3)
            self.assertEqual(len(doc.tables[0].rows), 9)
            self.assertEqual(doc.tables[0].cell(7, 2).text, "Present")
            self.assertEqual(doc.tables[0].cell(7, 3).text, "In app")
            self.assertIn("Review in app", Path(text).read_text(encoding="utf8"))
            history = History(directory)
            key = Path(path).stem
            views = history.views(key)
            self.assertEqual([v["report_photo"] for v in views], [None, 1, None, 2, 3, None])
            self.assertEqual([evidence_picture(history, key, v).width for v in views],
                             list(range(121, 127)))
            with history.connect() as db:
                saved = db.execute("SELECT image FROM local_photos").fetchall()
                self.assertEqual(len(saved), 3)
                self.assertTrue(all(data.startswith(PREFIX) for data, in saved))
                db.execute("UPDATE lectures SET recorded=?", ((datetime.now()-timedelta(days=16)).isoformat(),))
            with self.assertRaises(ValueError):
                history.local_photo(key, 1)
            history.purge()
            with history.connect() as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM local_photos").fetchone()[0], 0)

    def test_legacy_report_uses_original_image_order(self):
        with TemporaryDirectory() as folder:
            directory = Path(folder) / "reports"
            self.lecture.captures = self.lecture.captures[:2]
            with patch("report_generator.REPORTS_DIR", directory):
                path, _ = ReportGenerator().lecture_report(self.lecture, "10:00")
            self.assertEqual(evidence_picture(History(directory), Path(path).stem, {"position": 2}).width, 122)

    def test_review_place_is_protected_reversible_and_scoped(self):
        with TemporaryDirectory() as folder:
            directory = Path(folder) / "reports"
            history = History(directory)
            history.save("one", self.lecture, "10:00", datetime.now())
            history.save("two", self.lecture, "11:00", datetime.now())
            before = history.paired("one")
            history.save_place("one", "B", 4)
            self.assertIsNone(history.review_place("two"))
            self.assertEqual([r[-1] for r in history.find_lectures("trial", status="Saved place")], ["one"])
            with history.connect() as db:
                value, = db.execute("SELECT place FROM review_places").fetchone()
                self.assertTrue(value.startswith(PREFIX))
            history.save_place("one", "A", 6)
            for student, position in (("Missing", 2), ("A", 99)):
                with self.assertRaises(ValueError):
                    history.save_place("one", student, position)
            self.assertEqual(History(directory).review_place("one"), ("A", 6))
            history.clear_place("one")
            self.assertIsNone(history.review_place("one"))
            self.assertFalse(history.find_lectures(status="Saved place"))
            self.assertEqual(history.paired("one"), before)

    def test_expired_review_place_is_hidden_and_purged(self):
        with TemporaryDirectory() as folder:
            history = History(Path(folder) / "reports")
            history.save("key", self.lecture, "10:00", datetime.now())
            history.save_place("key", "A", 2)
            with history.connect() as db:
                db.execute("UPDATE lectures SET recorded=?", ((datetime.now()-timedelta(days=16)).isoformat(),))
            self.assertIsNone(history.review_place("key"))
            self.assertFalse(history.find_lectures(status="Saved place"))
            with self.assertRaises(ValueError):
                history.save_place("key", "B", 3)
            history.purge()
            with history.connect() as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM review_places").fetchone()[0], 0)
