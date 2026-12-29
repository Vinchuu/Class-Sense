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

    def test_embedding_batches(self):
        from core.inference import embedding_limit
        self.assertEqual(embedding_limit(1, False, 8), 1)
        self.assertEqual(embedding_limit("None", True, 8), 2)
        self.assertEqual(embedding_limit(None, False, 4), 4)
        self.assertEqual(embedding_limit(None, False, 8), 6)

    def test_partial_embedding_batch_keeps_face_order(self):
        import numpy as np
        from unittest.mock import patch
        from core.inference import embed_crops
        model = Mock(input_std=1., input_mean=0., input_size=(8, 8), input_name="image")
        model.session.get_inputs.return_value = [Mock(shape=[None,3,8,8])]
        sizes = []

        def infer(names, inputs):
            pixels = inputs["image"]
            sizes.append(len(pixels))
            return [np.repeat(pixels[:,0,0,0,None],512,axis=1)]

        model.session.run.side_effect = infer
        def crops():
            for i in range(13):
                self.assertEqual(len(sizes), i // 6)
                yield np.full((8,8,3), i, np.uint8)
        with patch("core.inference.LIGHT", False), patch("core.inference.THREADS", 8):
            vectors = embed_crops(model, crops())
        self.assertEqual(sizes, [6,6,1])
        self.assertEqual([v[0] for v in vectors], list(range(13)))

    def test_roll_sort(self):
        self.assertEqual(sorted(["A10","a2","A1","A20"],key=natural_key),["A1","a2","A10","A20"])

    def test_unresolved_enrollment_never_collects_photos(self):
        form = EnrollmentTab(Mock())
        self.assertFalse(form.needs_choice())
        form.queue_ids = ("a", "b")
        self.assertTrue(form.needs_choice())
        form.queue_ids = ()
        form.selected_label = "2 matches · choose a student"
        form.filter_waiting = Mock()
        form.frame = object()
        form.validate = Mock()
        form.capture()
        form.validate.assert_not_called()
        self.assertFalse(form.frame_used)
        form.selected_id = "b"
        form.capture()
        form.validate.assert_called_once_with([form.frame])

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
