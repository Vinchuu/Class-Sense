"""Paired decisions, quality checks, protected evidence and presentation screening."""
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import sys
import unittest
import cv2
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from core.attendance import Capture, Detection, Lecture, Policy
from core.analysis import inspect_view, coverage, compare, weak_regions
from core.history import History
from core.presentation import PresentationCheck
from core.protection import PREFIX
from report_generator import ReportGenerator
from tabs.insights import picture


class AnalysisTests(unittest.TestCase):
    def test_model_groups_skip_missing_timings_and_preserve_modes(self):
        from core.analysis import model_timings
        view = dict(camera=1, mode="Fast", detect_ms=20, embed_ms=30, total_ms=80, embedded=2)
        rows = list(model_timings([{}, view, dict(view, total_ms=100), dict(view, mode="Balanced")]))
        self.assertEqual(rows[1], (1, "Fast", 2, 4, 20, 30, 90, 100))
        self.assertEqual(rows[0][1], "Balanced")

    def test_benchmark_uses_total_time_and_nearest_rank(self):
        from core.analysis import model_timings
        sample = dict(camera=1, mode="Fast", detect_ms=3, embed_ms=5, total_ms=10, embedded=2)
        views = [sample]*19 + [dict(sample, total_ms=210), dict(sample, total_ms=float("nan")),
                              dict(sample, camera=2, total_ms=0)]
        rows = list(model_timings(views, benchmark=True))
        self.assertEqual(rows[0][-3:], (210, 10, 100))
        self.assertEqual(rows[1][-2:], ("—", "—"))

    def test_explain_attendance_distinguishes_support_from_certainty(self):
        from core.attendance import explain_attendance as why
        self.assertIn("strong", why("Present", 1))
        self.assertIn("distinct", why("Present", 3))
        self.assertIn("second checkpoint", why("Review", 1))
        self.assertIn("strong", why("Review", 2, strict=True))
        self.assertIn("60 s", why("Present", 2, paired=True))
        self.assertIn("does not establish absence", why("Not detected", 0))

    def test_confusion_counts_split_pending_by_actual_presence(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/"truth.csv"
            path.write_text("session,student,actual\nx,a,Present\nx,b,Absent\nx,c,Absent\n")
            rows = [("x","a","Review","Present"), ("x","b","Review","Review"),
                    ("x","c","Present","Not detected")]
            first, second = compare(rows, path, breakdown=True)
            from core.analysis import evaluation_csv
            report = evaluation_csv([first, second])
            self.assertIn("1,originals,3,1,0,1,1,1,1,1,", report)
            self.assertEqual(report, evaluation_csv(compare(rows[::-1], path, breakdown=True)))
            self.assertEqual(first[2:], (1,1,2,0,1,1,1,1))
            self.assertEqual(second[2:], (0,0,1,1,1,2,0,1))

    def test_drift_uses_only_current_roster_and_best_original(self):
        from core.analysis import drift_counts
        a, b = np.eye(2)
        self.assertEqual(drift_counts(["A", "B"], {"A":[b,a], "C":[b]},
                                      {"A":[a,-a], "B":[b], "C":[a]}, .5), (2,1))

    def test_camera_advice_and_selected_photo_order(self):
        from core.analysis import camera_advice
        from tabs.result_review import photo_index
        self.assertIn("left", camera_advice([(4,3,4)]))
        self.assertIn("right", camera_advice([(7,3,4)]))
        self.assertIn("tilting up", camera_advice([(0,3,4),(3,3,4)]))
        photos, _ = photo_index(self.lecture, [2,1])
        self.assertIs(photos[0][1], self.lecture.captures[1])

    def test_weak_regions_need_recurring_observed_failures(self):
        def frame(point, good=1):
            return dict(point=point, cells=[[0, 0], [4, good], [2, 2]])
        self.assertEqual(weak_regions([frame(1)] * 4), [])
        views = [frame(i) for i in (1, 2, 3)]
        self.assertEqual(weak_regions(views + [frame(4, 2)]), [(1, 3, 4)])
        self.assertFalse(weak_regions(views + [frame(i, 4) for i in (4, 5, 6)]))
        self.assertFalse(weak_regions([{}, {"cells": []}]))

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        self.photo = np.zeros((150,200,3),np.uint8)
        self.img = cv2.imencode(".jpg",self.photo)[1].tobytes()
        self.face = Detection((2,5,105,108),"P1",.42,"adaptive",spoof=.9, original_score=.41, stability=.77)
        self.view = Capture("09:02",[self.face],self.img,1,1,inspect_view(self.photo,[self.face]))
        self.lecture = Lecture("Test",("P1","P2"),Policy(),"09:00",[
            self.view, Capture("09:12",[self.face],self.img,1,2)])

    def test_trend_scope_and_duplicate_checks(self):
        from dataclasses import replace
        history = History(self.path / "reports")
        self.view.detections.append(self.face)
        now = datetime.now()
        for i in range(12):
            trial = replace(self.lecture, start=f"09:{i:02}",
                            roster=("P1","P3") if i==7 else self.lecture.roster,
                            term="Other" if i==6 else "", subject="Other" if i==5 else "Test")
            history.save(str(i),trial,"10:00",now)
        self.assertEqual([r[0] for r in history.trends("10")], ["10","9","8","4","3","2","1","0"])
        self.assertEqual(len(history.trends("11")), 8)
        cohort = [r[0] for r in history.trends("10")]
        self.assertEqual(history.recurring_cases(cohort)["P2"], (0, 8))
        self.assertFalse(history.recurring_cases(cohort[:2]))
        views = history.views("10", include_faces=False)
        self.assertEqual([v["duplicates"] for v in views], [1,0])
        self.assertEqual(views[0]["flagged"], 2)
        from core.analysis import camera_profiles
        with patch("core.history.decode", side_effect=AssertionError):
            self.assertEqual(camera_profiles(history.trend_metrics("10")), camera_profiles(views))
        self.assertFalse(history.trends("missing"))

    def test_threshold_curve_and_ties(self):
        from core.attendance import calibration_curve, best_cutoff
        path = self.path/"trial.csv"
        path.write_text("label,score\ngenuine,0.6\ngenuine,0.4\nimpostor,0.4\nimpostor,0.1\n")
        curve = calibration_curve(path)
        self.assertEqual(curve[39], (.4,1,2,0,2))
        self.assertEqual(curve[59], (.6,0,2,1,2))
        self.assertEqual(best_cutoff(curve), .6)

    def test_resource_advice_counts_checkpoints(self):
        from core.analysis import resource_advice
        v = dict(point=1, interval_s=10, total_ms=3000)
        self.assertIn("Light mode is active", resource_advice([], True))
        self.assertIn("offline CPU", resource_advice([{}], False))
        self.assertIn("One checkpoint", resource_advice([v,v], False))
        self.assertIn("longer interval", resource_advice([v,v,dict(v,point=2,total_ms=6000)], False))

    def test_find_lectures(self):
        history = History(self.path / "reports")
        with history.connect() as db:
            for i in range(14):
                db.execute("INSERT INTO lectures VALUES(?, '2026-10-20', ?, '09:00', '10:00', 6, ?)",
                           (str(i), "DBMS" if i else "Networks", f"{i:02}"))
                db.execute("INSERT INTO observations VALUES(?, 'P1','Student',?,1)",
                           (str(i), ["Not detected", "Review"][i] if i<2 else "Present"))
        self.assertEqual(len(history.find_lectures()), 13)
        self.assertEqual([r[-1] for r in history.find_lectures(offset=12)], ["1","0"])
        self.assertEqual([r[-1] for r in history.find_lectures("dbms", True)], ["1"])
        self.assertEqual(len(history.find_lectures("2026-10", True)), 2)
        self.assertEqual(history.find_lectures("%"), [])

    def test_preview_and_rejected_references_skip_embedding(self):
        from threading import Lock
        from types import SimpleNamespace
        from face_recognition_module import FaceRecognitionModule
        engine = FaceRecognitionModule.__new__(FaceRecognitionModule)
        engine.lock, engine.app = Lock(), object()
        face = SimpleNamespace(bbox=np.array([2,2,140,140]), det_score=.99, kps=np.zeros((5,2)))
        with patch("face_recognition_module.Regions") as regions, patch("face_recognition_module.embed_crops") as embed:
            for faces, reason in [([], "No face"), ([face,face], "Multiple"), ([face], "dark")]:
                regions.return_value.get.return_value = faces
                with self.assertRaisesRegex(ValueError,reason):
                    engine.enrollment_vector(self.photo)
            with patch("face_recognition_module.detect", return_value=[face]):
                annotated, usable, total = engine.framing(self.photo, False, [])
            self.assertEqual((usable,total), (0,1))
            self.assertTrue(annotated.any())
            self.assertFalse(self.photo.any())
            embed.assert_not_called()

    def test_adaptive_support(self):
        self.assertEqual(self.lecture.results(False)["P1"],"Review")
        self.assertEqual(self.lecture.results()["P1"],"Present")
        self.assertEqual(self.lecture.counts(False)["P1"],0)
        self.face.decision="strong"
        self.assertEqual(self.lecture.results(False),self.lecture.results())

    def test_paired_roll_call(self):
        path=self.path/"labels.csv"
        rows=[("L","P1","Review","Present"),("L","P2","Not detected","Not detected")]
        path.write_text("session,student,actual\nL,P1,Present\nL,P2,Absent\n")
        base,adapt=compare(rows,path)
        self.assertEqual(base,("N/A","0.0%",0,1,1))
        self.assertEqual(adapt,("100.0%","100.0%",0,0,0))
        for lines in ["L,P1,Present","L,P1,Absent\nL,P1,Present","L,P1,Absent\nZ,P2,Present"]:
            path.write_text("session,student,actual\n"+lines)
            with self.assertRaises(ValueError):
                compare(rows,path)

    def test_grid_and_low_detail(self):
        poor=Detection((168,115,199,149),None,0,"poor quality")
        metrics=inspect_view(self.photo,[poor,self.face])
        self.assertIn("Low light",metrics["warnings"])
        self.assertIn("Low detail",metrics["warnings"])
        grid=coverage([metrics,metrics])
        self.assertEqual(grid[11],[2,0])
        self.assertEqual(sum(cell[1] for cell in grid),2)

    def test_screening_skips_small_faces(self):
        tiny=Detection((0,0,30,40),"P1",.8,"strong")
        check=PresentationCheck()
        self.assertEqual(check.check(self.photo,[tiny]),"Insufficient detail")
        self.assertIsNone(check.session)
        self.assertTrue(self.face.flagged)
        self.assertEqual(check.check(self.photo,[self.face]),"Checked")
        self.assertTrue(0 <= self.face.spoof <= 1)

    def test_timeline_dedup_and_expiry(self):
        directory=self.path/"reports"
        history=History(directory)
        history.checkpoint(self.lecture,[self.view],[])
        draft=history.recover(self.lecture.draft_id)
        self.assertTrue(draft.captures[0].detections[0].flagged)
        self.assertEqual(draft.captures[0].detections[0].stability,.77)
        self.assertEqual(draft.captures[0].detections[0].original_score,.41)
        self.assertEqual(draft.captures[0].metrics,self.view.metrics)
        with patch("report_generator.REPORTS_DIR",directory):
            doc=Path(ReportGenerator().lecture_report(self.lecture,"09:30")[0])
        self.assertEqual(picture(doc,2).size,(200,150))
        key=doc.stem
        self.assertEqual(history.paired(key)[0][2:4],("Review","Present"))
        self.assertTrue(history.views(key)[0]["faces"][0][-1])
        with history.connect() as db:
            self.assertTrue(db.execute("SELECT faces FROM camera_views").fetchone()[0].startswith(PREFIX))
            db.execute("UPDATE lectures SET recorded=?",((datetime.now()-timedelta(days=16)).isoformat(),))
        self.assertIsNone(history.views(key)[0]["faces"])
        history.purge()
        with history.connect() as db:
            self.assertIsNone(db.execute("SELECT faces FROM camera_views").fetchone()[0])
        self.assertTrue(history.paired(key))
