"""Extra checks cannot change regular slots or substitute an unobserved timestamp."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from core.attendance import Capture, Detection, Lecture, Policy
from core.capture_schedule import CaptureSchedule, lecture_coverage


class Followups(unittest.TestCase):
    def last(self, enabled=True, stamp=3000, decision="probable"):
        plan = CaptureSchedule(0,3600,600,followups=enabled)
        view = Capture("09:50",[Detection((),"A",.55,decision)],None,1,1,plan.record_attempt(stamp))
        lecture = Lecture("Trial",("A",),Policy(),"09:00",[view],guarded_timing=True)
        plan.plan_followup([view],*lecture.assess())
        return plan, lecture

    def test_late_candidate_needs_new_observation(self):
        plan, lecture = self.last()
        self.assertEqual(lecture.results()["A"],"Review")
        self.assertIsNone(plan.extra_attempt(3074,{1:1}))
        self.assertIsNone(plan.extra_attempt(3075,{}))
        frames, timing = plan.extra_attempt(3080,{1:1})
        self.assertEqual(timing["elapsed_s"],3080)
        self.assertIsNone(timing["scheduled_s"])
        self.assertIsNone(plan.extra_attempt(3081,frames))
        lecture.captures.append(Capture("09:51",lecture.captures[0].detections,None,1,2,timing))
        self.assertEqual(lecture.results()["A"],"Present")
        self.assertEqual(lecture_coverage(lecture).extras,1)

    def test_ineligible_checks(self):
        for args in (dict(enabled=False),dict(stamp=3525),dict(stamp=2400),dict(decision="ambiguous")):
            self.assertIsNone(self.last(**args)[0].extra_due)
        plan,_ = self.last()
        plan.record_attempt(3080,manual=True)
        self.assertIsNone(plan.extra_due)
