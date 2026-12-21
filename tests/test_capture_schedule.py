import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from core.capture_schedule import CaptureSchedule


class ScheduleTests(unittest.TestCase):
    def setUp(self):
        self.start = 125.25
        self.plan = CaptureSchedule(self.start, 3600, 600)

    def test_one_hour_no_accumulated_drift(self):
        for minute in range(0, 60, 10):
            due = self.start + 60*minute
            self.assertEqual(self.plan.due, due)
            self.assertTrue(self.plan.submitted(due + 6.25))
        self.assertEqual(self.plan.due, self.plan.end)
        self.assertFalse(self.plan.submitted(self.plan.end))

    def test_manual_early_and_due(self):
        self.plan.submitted(self.start)
        self.assertFalse(self.plan.submitted(self.start + 540))
        self.assertEqual(self.plan.due, self.start + 600)
        self.assertTrue(self.plan.submitted(self.start + 600))
        self.assertEqual(self.plan.due, self.start + 1200)

    def test_outage_does_not_queue_old_checkpoints(self):
        now = self.start + 1550
        self.assertTrue(self.plan.submitted(now))
        self.assertFalse(self.plan.submitted(now + .2))
        self.assertEqual(self.plan.due, self.start + 1800)

    def test_retry_rejoins_original_schedule(self):
        self.plan.submitted(self.start)
        self.plan.retry(self.start + 5)
        self.assertEqual(self.plan.due, self.start + 15)
        self.plan.submitted(self.plan.due)
        self.plan.retry(self.start + 595)
        self.assertEqual(self.plan.due, self.start + 600)

    def test_partial_final_interval(self):
        plan = CaptureSchedule(self.start, 61, 60)
        plan.submitted(self.start + 60)
        self.assertEqual(plan.due, plan.end)
        plan.retry(self.start + 60.5)
        self.assertEqual(plan.due, plan.end)
