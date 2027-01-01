"""Isolated tests for recovery, retention and ranking behavior."""
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import sys
import unittest

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from core.attendance import Capture, Detection, Lecture, Policy
from core.database import FaceDatabase
from core.quality import check_support, reference_check, supports_update
from core.history import History
from core.protection import PREFIX
from core.registry import Registry, Student, unit
from report_generator import ReportGenerator


class OptimizationTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.folder = self.root / "reports"
        self.history = History(self.folder)
        self.lecture = Lecture("Trial", ("A", "B"), Policy(), "09:00", labels={"A": "Student A"})
        self.photo = cv2.imencode(".jpg", np.zeros((120,120,3), np.uint8))[1].tobytes()

    def view(self, point, camera=1):
        face = Detection((1,2,3,4), "A", .56, "probable", np.ones(512))
        return Capture("09:10", [face], self.photo, camera, point)

    def test_single_outlier_cannot_confirm_a_returning_visitor_with_photo_support(self):
        a, b = np.eye(2, dtype=np.float32)
        db = FaceDatabase(self.root/"photo.pkl")
        db.data = {"A": [a]*4 + [b]}
        visitor = .34*a + np.sqrt(1-.34**2)*b
        self.assertFalse(self.lecture.photo_consensus)
        self.lecture.photo_consensus = True
        self.assertEqual(reference_check(db.data["A"], Policy()), ((5,), .55))
        for probe, expected in ((visitor, "Review"), (a, "Present")):
            faces = [Detection((), *Policy().decide(db.best_match(probe)), sample=probe)
                     for _ in range(2)]
            self.lecture.captures = [Capture("09:10", [f], None, checkpoint=i+1)
                                     for i, f in enumerate(faces)]
            self.assertEqual(self.lecture.results()["A"], "Present")
            check_support(self.lecture, faces, [probe]*2, db.data)
            self.assertEqual(self.lecture.results()["A"], expected)
            if expected == "Review":
                self.assertIsNone(faces[0].sample)

    def test_photo_support_preserves_clean_adaptive_matches_and_caps_cutoff(self):
        a, b = np.eye(2, dtype=np.float32)
        refs = [a]*5
        face = Detection((), "A", .4, "adaptive")
        self.assertEqual(check_support(self.lecture, [face], [.4*a+.9165*b], {"A": refs}), 0)
        self.assertTrue(supports_update(refs, a, Policy()))
        self.assertFalse(supports_update([a,a,b,b,b], a, Policy()))
        self.assertFalse(supports_update([a,a], a, Policy()))
        self.assertEqual(reference_check([a,a,b,b,b], Policy(margin=.2))[1], .65)
        face = Detection((), "A", .53, "probable")
        self.assertEqual(check_support(self.lecture, [face], [a], {"A": [a]*4+[b]}), 1)

    def test_semester_check_requires_an_equal_or_better_qualifying_match(self):
        db = FaceDatabase(self.root/"cross.pkl")
        a,b = np.eye(2, dtype=np.float32)
        db.data = {"A":[a], "B":[b], "outside":[.6*a+.8*b]}
        faces = [Detection((), "A", value, "probable") for value in (.59, .6, .61)]
        faces.append(Detection((), "A", .8, "probable", original_score=.45))
        faces.append(Detection((), "A", .45, "review"))
        def held():
            return db.roster_conflicts([a]*len(faces), faces, ("A","B"), db.data, Policy())
        self.assertEqual(held(), {0,1,3})
        self.assertEqual(db.roster_conflicts([a]*len(faces), faces, ("A","B"), db.data,
                                             Policy(), guard_margin=True), {0,1,2,3})
        db.data["outside"] = [.49*a]
        self.assertEqual(held(), set())
        self.assertTrue(all(face.student=="A" for face in faces))

    def test_semester_check_chunks_outside_references_and_keeps_roster_private(self):
        db = FaceDatabase(self.root/"check.pkl")
        a,b = np.eye(2, dtype=np.float32)
        db.data = {str(i): [a] for i in range(260)}
        db.data["other"] = [b]
        faces = [Detection((), "0", .71, "strong") for _ in range(258)]
        self.assertEqual(db.roster_conflicts([b]*258, faces, ["0"], db.data, Policy()), set(range(258)))
        self.assertFalse(db.roster_conflicts([b]*258, faces, ["0"], ["0"], Policy()))
        for face in faces:
            face.decision = "roster conflict"
        lecture = Lecture("T", ("0",), Policy(), "09:00", [Capture("09:01",faces,b"")])
        self.assertEqual(lecture.results(), {"0":"Review"})
        self.assertFalse(lecture.counts())

    def test_two_candidates_preserve_ranking_with_ties_and_negative_scores(self):
        rng = np.random.default_rng(318)
        db = FaceDatabase(self.root / "rank.pkl")
        db.data = {str(i): [unit(rng.normal(size=512))] for i in range(200)}
        db.data["1"] = db.data["0"]
        probes = [db.data["0"][0], -db.data["0"][0], np.zeros(512), *rng.normal(size=(12, 512))]
        for count in (0, 1, 2, 3, 200):
            roster = list(db.data)[:count]
            self.assertEqual(db.candidates(probes, roster),
                             [row[:2] for row in db.rank_batch(probes, roster)])

    def test_large_roster_top_three_exactly_matches_sort(self):
        from itertools import product
        from core.database import five_reference_mean
        rng = np.random.default_rng(327)
        for scores in (np.array(list(product([-.5, 0, .5], repeat=5)), np.float32)[None],
                       rng.normal(size=(200,200,5)).astype(np.float32)):
            expected = np.sort(scores)[:, :, -3:].mean(axis=2)
            np.testing.assert_array_equal(five_reference_mean(scores), expected)

    def test_live_samples_limit_only_temporary_vectors(self):
        for point in range(1, 13):
            views = [self.view(point, i) for i in (1, 2)]
            for v in views:
                v.detections[0].decision = "strong"
                v.detections[0].score = .7 + v.camera/10
            self.lecture.append_checkpoint(views)
        retained = [(v.checkpoint, v.camera) for v in self.lecture.captures
                    if v.detections[0].sample is not None]
        self.assertEqual(retained, [(i,2) for i in (1,2,3,4,9,10,11,12)])
        self.assertEqual(self.lecture.counts()["A"], 12)

    def test_long_lecture_releases_only_committed_photos_and_preserves_review(self):
        originals = []
        for point in range(1, 31):
            pair = [self.view(point, 1), self.view(point, 2)]
            for view in pair:
                view.image = self.photo + bytes((point, view.camera))
                originals.append(view.image)
            self.history.checkpoint(self.lecture, pair, [], release_images=True)
            self.lecture.captures.extend(pair)
        self.assertTrue(all(v.image is None for v in self.lecture.captures))
        self.assertEqual(self.lecture.captures[13].image_bytes(), originals[13])
        before = self.lecture.results()
        with patch("report_generator.REPORTS_DIR", self.folder):
            ReportGenerator().lecture_report(self.lecture, "10:00")
        self.assertLessEqual(sum(v.image is not None for v in self.lecture.captures), 3)
        self.assertEqual([v.image_bytes() for v in self.lecture.captures], originals)
        self.assertEqual(self.lecture.results(), before)
        self.assertFalse(self.history.unfinished())

    def test_checkpoint_failure_keeps_photo_and_missing_source_rolls_back(self):
        import sqlite3
        view = self.view(1)
        self.history.checkpoint(self.lecture, [view], [], release_images=True)
        duplicate = self.view(1)
        with self.assertRaises(sqlite3.IntegrityError):
            self.history.checkpoint(self.lecture, [duplicate], [], release_images=True)
        self.assertEqual(duplicate.image, self.photo)
        self.lecture.captures.append(view)
        with self.history.connect() as db:
            db.execute("DELETE FROM draft_views")
        with self.assertRaises(ValueError):
            self.history.save("missing", self.lecture, "10:00", datetime.now(), {})
        self.assertFalse(self.history.sessions())
        with self.assertRaises(ValueError):
            view.image_bytes()

    def test_paired_does_not_count_neighboring_seconds_or_duplicate_angles(self):
        lec = self.lecture
        lec.paired_timing = True
        for point, camera, elapsed in ((1,1,0),(1,2,0),(2,1,59)):
            view = self.view(point,camera)
            view.metrics["elapsed_s"] = elapsed
            lec.captures.append(view)
        lec.captures[0].detections[0].decision = "strong"
        self.assertEqual(lec.results()["A"], "Review")
        lec.captures[-1].metrics.clear()
        self.assertEqual(lec.results()["A"], "Review")
        lec.captures[-1].metrics["elapsed_s"] = 60
        lec.captures[0].detections[0].decision = "probable"
        lec.captures[-1].detections[0].decision = "adaptive"
        self.assertEqual(lec.results()["A"], "Present")
        self.assertEqual(lec.results(False)["A"], "Review")
        self.history.checkpoint(lec, lec.captures, [])
        restored = self.history.recover(lec.draft_id)
        self.assertTrue(restored.paired_timing)
        self.assertEqual(restored.assess(), lec.assess())
        self.assertEqual(restored.assess()[1], restored.counts())

    def test_time_confirmation_survives_recovery_and_respects_cameras(self):
        lecture = self.lecture
        lecture.strict_timing = True
        for point, camera, elapsed, decision in [(1,1,0,"strong"),(1,2,0,"strong"),(2,1,59,"probable")]:
            v = self.view(point, camera)
            v.metrics["elapsed_s"] = elapsed
            v.detections[0].decision = decision
            lecture.captures.append(v)
        self.assertEqual(lecture.results()["A"], "Review")
        lecture.captures[-1].metrics["elapsed_s"] = 60
        self.assertEqual(lecture.results()["A"], "Present")
        lecture.captures[-1].detections[0].decision = "adaptive"
        self.assertEqual(lecture.results(False)["A"], "Review")
        self.history.checkpoint(lecture, lecture.captures, [])
        restored = self.history.recover(lecture.draft_id)
        self.assertTrue(restored.strict_timing)
        self.assertEqual(restored.results()["A"], "Present")
        for v in lecture.captures:
            v.detections[0].decision = "probable"
        self.assertEqual(lecture.results()["A"], "Review")
        lecture.strict_timing = False
        self.assertEqual(lecture.results()["A"], "Present")

    def test_checkpoint_roundtrip_and_replay(self):
        self.history.checkpoint(self.lecture, [self.view(1), self.view(1, 2)], [])
        self.history.checkpoint(self.lecture, [self.view(2)], [2])
        reopened = History(self.folder)
        key, _, count = reopened.unfinished()[0]
        self.assertEqual(count, 2)
        with reopened.connect() as db:
            blobs = db.execute("SELECT details,image FROM draft_views").fetchone()
            self.assertTrue(all(b.startswith(PREFIX) for b in blobs))
        restored = reopened.recover(key)
        self.assertEqual(restored.results(), {"A": "Present", "B": "Not detected"})
        self.assertEqual(restored.missing, {2: "2"})
        self.assertEqual(restored.captures[0].image, self.photo)
        self.assertIsNone(restored.captures[0].detections[0].sample)
        with patch("report_generator.REPORTS_DIR", self.folder):
            files = ReportGenerator().lecture_report(restored, "09:10")
            self.assertIn("Recovered", Path(files[1]).read_text())
            with self.assertRaises(ValueError):
                ReportGenerator().lecture_report(restored, "09:10")
        self.assertFalse(reopened.unfinished())
        self.assertEqual(len(list(self.folder.glob("*.docx"))), 1)
        self.assertEqual(reopened.dashboard()[0], (1, 1, 0))

    def test_save_failure_preserves_draft(self):
        self.history.checkpoint(self.lecture, [self.view(1)], [])
        with self.history.connect() as db:
            db.execute("""CREATE TRIGGER failure BEFORE INSERT ON observations
                       BEGIN SELECT RAISE(ABORT, 'Interrupted'); END""")
        import sqlite3
        with patch("report_generator.REPORTS_DIR", self.folder), self.assertRaises(sqlite3.IntegrityError):
            ReportGenerator().lecture_report(self.history.recover(self.lecture.draft_id), "09:30")
        self.assertTrue(self.history.unfinished())
        self.assertFalse(list(self.folder.glob("*.docx")))
        self.assertFalse(self.history.dashboard()[1])

    def test_expiry(self):
        self.history.checkpoint(self.lecture, [self.view(1)], [])
        with self.history.connect() as db:
            db.execute("UPDATE drafts SET created=?", ((datetime.now()-timedelta(days=16)).isoformat(),))
        self.assertFalse(self.history.unfinished())
        with self.assertRaises(ValueError):
            self.history.recover(self.lecture.draft_id)
        self.history.purge()
        with self.history.connect() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM draft_views").fetchone()[0], 0)

    def test_filtered_gallery(self):
        registry = Registry(self.root / "test.sqlite")
        for key, vector in zip(("A", "B"), np.eye(2, 512), strict=True):
            registry.enroll(Student(key, "Test", "D", key), [(self.photo, vector)] * 5)
            registry.approve(key, vector)
        originals, recent = registry.gallery("A")
        self.assertEqual(list(originals), ["A"])
        self.assertEqual(list(recent), ["A"])

    def test_ranking_matches_reference(self):
        db = FaceDatabase(self.root / "empty.pkl")
        rng = np.random.default_rng(123)
        probes = [unit(rng.normal(size=512)) for _ in range(4)]
        db.data = {str(i): [unit(rng.normal(size=512)) for _ in range(i%5+1)] for i in range(20)}
        roster = tuple(db.data)[:-1]
        for probe, row in zip(probes, db.candidates(probes, roster)):
            expected = sorted(((k, np.mean(sorted(probe @ v for v in db.data[k])[-3:]))
                               for k in roster), key=lambda x: -x[1])[:2]
            self.assertEqual([k for k, _ in row], [k for k, _ in expected])
            np.testing.assert_allclose([s for _, s in row], [s for _, s in expected], atol=1e-6)
        self.assertEqual(db.candidates(probes, []), [[] for _ in probes])
        self.assertEqual(db.candidates([], roster), [])
