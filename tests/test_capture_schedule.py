import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from core.capture_schedule import CaptureSchedule, schedule_minutes, describe_schedule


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


class SettingsScheduleTests(unittest.TestCase):
    def test_single_and_uneven_intervals(self):
        self.assertIn("1 capture at the start", describe_schedule(schedule_minutes("45", "45")))
        self.assertEqual(list(schedule_minutes("45", "20")), [0, 20, 40])

    def test_large_schedule_summary(self):
        summary = describe_schedule(schedule_minutes("1440", "1"))
        self.assertIn("1,440 captures", summary)
        self.assertIn("minute 1439", summary)
        self.assertLess(len(summary), 70)

    def test_invalid_inputs(self):
        for values in [("", "1"), ("15", "1.5"), ("15", "0"), ("−5", "2"),
                       ("20", "25"), ("1441", "10")]:
            with self.subTest(values=values), self.assertRaises(ValueError):
                schedule_minutes(*values)
