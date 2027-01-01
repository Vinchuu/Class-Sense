"""Day 20 rule boundaries and replay selection."""
from datetime import datetime
from io import BytesIO
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from core.attendance import Capture, Detection, Lecture, Policy, explain_attendance
from core.frozen_trial import RULES, select, replay, summarize
from core.history import History


class GuardedTests(unittest.TestCase):
    def setUp(self):
        self.lecture = Lecture("Trial",("a",),Policy(),"09:00",guarded_timing=True)

    def add(self, point, stamp, score=.6, decision="probable", flagged=False, camera=1):
        face = Detection((0,0,4,4),"a",score,decision,spoof=.9 if flagged else None)
        self.lecture.captures.append(Capture("09:00",[face],None,camera,point,dict(elapsed_s=stamp)))

    def test_single_boundary_and_custom_threshold(self):
        self.add(1,0,.74999,"strong")
        self.assertEqual(self.lecture.results()["a"],"Review")
        self.lecture.captures[0].detections[0].score = .75
        self.assertEqual(self.lecture.results()["a"],"Present")
        self.lecture.policy = Policy(strong=.95)
        self.lecture.captures[0].detections[0].score = 1
        self.assertEqual(self.lecture.results()["a"],"Review")
        self.lecture.guarded_timing = False
        self.assertEqual(self.lecture.results()["a"],"Present")

    def test_cameras_do_not_confirm_each_other_or_conflicting_time(self):
        self.add(1,0)
        self.add(1,0,camera=2)
        self.assertEqual(self.lecture.counts()["a"],1)
        self.add(2,59.999)
        self.assertEqual(self.lecture.results()["a"],"Review")
        self.lecture.captures[-1].metrics["elapsed_s"] = 60
        self.assertEqual(self.lecture.results()["a"],"Present")
        self.lecture.captures[1].metrics["elapsed_s"] = 1
        self.assertEqual(self.lecture.results()["a"],"Review")

    def test_flags_and_adaptive_baseline(self):
        self.add(1,0,.98,"strong",True)
        self.assertEqual(self.lecture.counts()["a"],0)
        self.add(2,60,.4,"adaptive")
        self.assertEqual(self.lecture.results()["a"],"Review")
        self.add(3,120)
        self.assertEqual(self.lecture.results()["a"],"Present")
        self.assertEqual(self.lecture.results(False)["a"],"Review")
        self.assertIn("0.75",explain_attendance("Review",1,guarded=True,solo=.75))

    def test_recovery_and_history_keep_policy(self):
        self.add(1,0,.73,"strong")
        self.add(2,70,.89,"strong",True)
        with TemporaryDirectory() as root:
            history = History(Path(root)/"reports")
            image = BytesIO()
            Image.new("RGB",(8,8)).save(image,"JPEG")
            for v in self.lecture.captures:
                v.image = image.getvalue()
                history.checkpoint(self.lecture,[v],[])
            recovered = history.recover(self.lecture.draft_id,release_images=True)
            self.assertTrue(recovered.guarded_timing)
            self.assertEqual(recovered.results()["a"],"Review")
            history.save("test",recovered,"10:00",datetime.now())
            views = history.views("test",include_faces=False)
            self.assertEqual([v["counted_students"] for v in views],[1,0])
            self.assertEqual(views[0]["solo_threshold"],.75)

    def test_guarded_exports_and_history_agree(self):
        from unittest.mock import patch
        from docx import Document
        from report_generator import ReportGenerator
        self.add(1,0,.74,"strong")
        self.add(2,70,.98,"strong",True)
        with TemporaryDirectory() as root:
            folder = Path(root)/"reports"
            image = BytesIO()
            Image.new("RGB",(12,12)).save(image,"JPEG")
            for view in self.lecture.captures:
                view.image = image.getvalue()
            with patch("report_generator.REPORTS_DIR", folder):
                doc, text = ReportGenerator().lecture_report(self.lecture, "10:00")
            report = Document(doc)
            self.assertEqual(report.tables[0].rows[1].cells[2].text, "Review")
            self.assertIn("Guarded", Path(text).read_text(encoding="utf-8-sig"))
            self.assertTrue(any("0.75" in p.text for p in report.paragraphs))
            self.assertEqual(History(folder).paired(Path(doc).stem)[0][3], "Review")

    def test_outage_budget_vetoes_an_aggressive_rule(self):
        scores = [dict(rule=k,outage=outage,true_marks=100,present_review=0,present_undetected=0,
                       false_marks=4) for k in RULES for outage in (False, True)]
        for row in scores:
            if row["rule"] == "Separated":
                row["false_marks"] = 0
                if row["outage"]:
                    row.update(true_marks=98,present_review=2)
            if row["rule"] == "Guarded":
                row["false_marks"] = 2
        self.assertEqual(select(scores),"Guarded")

    def test_paired_denominators(self):
        rows = list(replay([111,112,113], Policy(), RULES))
        self.assertEqual(len(rows), 2400)
        for row in summarize(rows):
            self.assertEqual(row["true_marks"]+row["present_review"]+row["present_undetected"],240)
            self.assertEqual(row["false_marks"]+row["absent_review"]+row["absent_undetected"],60)
