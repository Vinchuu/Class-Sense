"""Deterministic checks for the smartboard and lower resource presets."""
import sys
from pathlib import Path
import unittest
from unittest.mock import Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from core.performance import limits
from tabs.students_tab import natural_key
from tabs.enrollment_tab import EnrollmentTab


class DayOneControls(unittest.TestCase):
    def test_light_limits(self):
        self.assertEqual(limits(None),(True,1))
        self.assertEqual(limits(4),(True,2))
        self.assertEqual(limits(16),(False,8))
        self.assertEqual(limits(16,True),(True,2))

    def test_roll_sort(self):
        self.assertEqual(sorted(["A10","a2","A1","A20"],key=natural_key),["A1","a2","A10","A20"])

    def test_guided_capture_skips_reused_frame(self):
        form = EnrollmentTab(Mock())
        form.reader = Mock()
        form.frame = None
        form.camera_active = form.guided = True
        form.hint,form.show_frame,form.validate = Mock(),Mock(),Mock()
        form.preview_frame()
        form.capture()
        form.preview_frame()
        form.capture()
        self.assertEqual(form.validate.call_count,1)
        self.assertIsNotNone(form.guidance_timer)
        form.reader.snapshot.return_value = object()
        form.preview_frame()
        form.capture()
        self.assertEqual(form.validate.call_count,2)

    def test_guidance_pace_and_cancellation(self):
        form = EnrollmentTab(Mock())
        form.capture = Mock()
        form.guided = True
        form.schedule_guided()
        self.assertEqual(form.app.after.call_args.args[0],2000)
        form.schedule_guided(accepted=True)
        delay,callback = form.app.after.call_args.args
        self.assertEqual(delay,1350)
        form.generation += 1
        callback()
        form.capture.assert_not_called()
