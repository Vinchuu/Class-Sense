"""Synthetic lecture evidence, including outages and recovered drafts."""
from pathlib import Path
import sys
from random import Random
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from core.attendance import Capture, Detection, Lecture, Policy
from core.capture_schedule import CaptureSchedule, lecture_coverage, timing_warning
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

    def test_fractional_minute_boundary_across_cameras_and_recovery(self):
        self.lecture.paired_timing = True
        first = self.capture(.95)
        second = self.capture(60.05, manual=True)
        for view in first + second:
            view.detections.append(Detection((), "A", .81, "strong"))
        self.assertEqual(self.lecture.results()["A"], "Review")
        self.assertEqual(self.lecture.counts()["A"], 2)
        self.assertEqual(lecture_coverage(self.lecture).extras, 1)
        with TemporaryDirectory() as folder:
            history = History(Path(folder) / "reports")
            history.checkpoint(self.lecture, first, [])
            history.checkpoint(self.lecture, second, [])
            recovered = history.recover(self.lecture.draft_id)
            self.assertEqual(recovered.assess(), self.lecture.assess())
        third = self.capture(60.95, manual=True)
        third[1].detections.append(Detection((), "A", .55, "probable"))
        self.assertEqual(self.lecture.results()["A"], "Present")

    def test_conflict_order_cannot_change_confirmations(self):
        self.lecture.strict_timing = True
        first = self.capture(0)
        second = self.capture(61, manual=True)
        first[0].detections.append(Detection((), "A", .81, "strong"))
        second[0].detections.append(Detection((), "A", .55, "probable"))
        self.assertEqual(self.lecture.results()["A"], "Present")
        for bad in (59, None, True, float("nan"), float("inf"), -1, "61"):
            second[1].metrics = dict(second[0].metrics, elapsed_s=bad)
            for _ in range(2):
                self.lecture.captures.reverse()
                self.assertEqual(self.lecture.results()["A"], "Review")
                self.assertEqual(self.lecture.counts()["A"], 2)
                self.assertIsNone(lecture_coverage(self.lecture))
                self.assertIn("excluded", timing_warning(self.lecture, None))
        self.lecture.strict_timing = False
        self.assertEqual(self.lecture.results()["A"], "Present")

    def test_missing_schedule_field_in_second_camera_does_not_break_export(self):
        from io import BytesIO
        from unittest.mock import patch
        from docx import Document
        from PIL import Image
        from report_generator import ReportGenerator

        views = self.capture(1.25)
        views[1].metrics = dict(views[0].metrics)
        del views[1].metrics["manual"]
        image = BytesIO()
        Image.new("RGB", (100, 100)).save(image, format="JPEG")
        for view in views:
            view.image = image.getvalue()
        self.assertIsNone(lecture_coverage(self.lecture))
        with TemporaryDirectory() as folder, patch("report_generator.REPORTS_DIR", Path(folder) / "reports"):
            doc, text = ReportGenerator().lecture_report(self.lecture, "23:46")
            self.assertIn("Schedule coverage unavailable", Path(text).read_text(encoding="utf8"))
            self.assertTrue(any("Schedule coverage unavailable" in p.text for p in Document(doc).paragraphs))

    def test_fractional_slot_edges_and_outage(self):
        self.capture(599.99)
        self.assertEqual(lecture_coverage(self.lecture).expected, 1)
        self.capture(1200.01)
        coverage = lecture_coverage(self.lecture)
        self.assertEqual((coverage.expected, coverage.missing), (3, (600,)))
        self.assertIs(type(self.lecture.captures[-1].metrics["scheduled_s"]), int)

    def test_out_of_range_times_do_not_supply_confirmation(self):
        self.lecture.paired_timing = True
        for view in self.capture(0) + self.capture(600):
            view.detections.append(Detection((), "A", .81, "strong"))
        self.lecture.captures[-1].metrics["elapsed_s"] = 3600
        self.assertEqual(self.lecture.results()["A"], "Review")
        self.assertIsNone(lecture_coverage(self.lecture))
        self.assertIn("excluded 1 checkpoint", timing_warning(self.lecture, None))
        for view in self.capture(1200):
            view.detections.append(Detection((), "A", .81, "strong"))
        self.assertEqual(self.lecture.results()["A"], "Present")

    def test_every_millisecond_offset_at_the_minute_boundary(self):
        self.lecture.paired_timing = True
        face = Detection((), "A", .81, "strong")
        for ms in range(1000):
            plan = CaptureSchedule(100.0, 3600, 60)
            first = plan.record_attempt(100.0 + ms / 1000)
            second = plan.record_attempt(100.0 + (ms + 60000) / 1000)
            self.lecture.captures = [Capture("09:00", [face], b"", 1, 1, first),
                                     Capture("09:01", [face], b"", 1, 2, second)]
            self.assertEqual(self.lecture.results()["A"], "Present", ms)
            second["elapsed_s"] -= .000001
            self.assertEqual(self.lecture.results()["A"], "Review", ms)

    def test_two_camera_boundary_sweep_against_integer_millisecond_truth(self):
        rng = Random(11)
        face = Detection((), "A", .8, "strong")
        for index in range(10000):
            offset, gap = rng.randrange(1000), rng.randrange(59000, 61001)
            self.lecture.paired_timing = bool(index % 2)
            self.lecture.strict_timing = not self.lecture.paired_timing
            self.lecture.captures.clear()
            plan = CaptureSchedule(100.0, 3600, 60)
            for point, ms in enumerate((offset, offset + gap), 1):
                row = plan.record_attempt(100.0 + ms / 1000, manual=True)
                for camera in (1, 2):
                    self.lecture.captures.append(Capture("09:00", [face], b"", camera, point, row))
            expected = "Present" if gap >= 60000 else "Review"
            self.assertEqual(self.lecture.results()["A"], expected, (index, offset, gap))
