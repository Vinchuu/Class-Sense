"""Synthetic lecture evidence, including outages and recovered drafts."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from core.attendance import Capture, Lecture, Policy
from core.capture_schedule import CaptureSchedule, lecture_coverage
from core.history import History


class CoverageTests(unittest.TestCase):
    def setUp(self):
        self.lecture = Lecture("Trial", ("A",), Policy(), "23:45")
        self.schedule = CaptureSchedule(452.5, 3600, 600)

    def capture(self, seconds, manual=False):
        metrics = self.schedule.record_attempt(self.schedule.start + seconds, manual)
        point = len(self.lecture.checkpoints()) + 1
        views = [Capture("00:00", [], b"test", camera, point, metrics) for camera in (1, 2)]
        self.lecture.captures.extend(views)
        return views

    def test_outage_does_not_count_as_empty_room(self):
        self.capture(2)
        self.capture(100, True)
        self.capture(1900)
        self.lecture.stopped_s = 3605
        coverage = lecture_coverage(self.lecture)
        self.assertEqual(coverage.summary(), "2/6 scheduled checkpoints recorded   ·   1 extra")
        self.assertIn("10–20, 40–50", coverage.gaps())
        self.assertEqual(len(self.lecture.checkpoints()), 3)
        self.assertEqual(self.lecture.results(), {"A": "Not detected"})

    def test_early_stop_and_due_manual(self):
        self.capture(0)
        self.capture(605, True)
        self.lecture.stopped_s = 1199
        coverage = lecture_coverage(self.lecture)
        self.assertEqual((coverage.expected, coverage.extras, coverage.gaps()), (2, 0, ""))

    def test_failure_retry_and_final_gap(self):
        self.schedule.record_attempt(self.schedule.start)
        self.schedule.retry(self.schedule.start + 2)
        self.capture(12)
        self.lecture.stopped_s = 601
        self.assertEqual(lecture_coverage(self.lecture).missing, (600,))

    def test_recovery_limits_claims_to_last_saved_capture(self):
        with TemporaryDirectory() as folder:
            history = History(Path(folder) / "reports")
            history.checkpoint(self.lecture, self.capture(5), [])
            history.checkpoint(self.lecture, self.capture(1220), [])
            recovered = history.recover(self.lecture.draft_id)
            coverage = lecture_coverage(recovered)
            self.assertEqual(coverage.expected, 3)
            self.assertEqual(coverage.missing, (600,))

    def test_old_drafts_and_uploads_do_not_invent_schedule(self):
        self.lecture.captures.append(Capture("00:00", [], b""))
        self.assertIsNone(lecture_coverage(self.lecture))

    def test_deadline_rejects_new_capture(self):
        with self.assertRaises(ValueError):
            self.schedule.record_attempt(self.schedule.end)
