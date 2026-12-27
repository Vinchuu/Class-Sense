"""Check frozen video without using a real device."""
import sys
import unittest
import weakref
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from core.frame_history import FrameHistory


class FrameHistoryTests(unittest.TestCase):
    def setUp(self):
        self.history = FrameHistory()
        self.frame = np.arange(120, dtype=np.uint8).reshape(5, 8, 3)

    def test_repeated_pixels_in_new_arrays(self):
        self.history.recorded(self.history.identify(1, self.frame))
        self.assertIsNone(self.history.identify(1, self.frame.copy()))
        self.assertIsNone(self.history.identify(1, np.asfortranarray(self.frame)))

    def test_changed_frame_and_returning_loop(self):
        self.history.recorded(self.history.identify(1, self.frame))
        changed = self.frame.copy()
        changed[-1, -1, -1] ^= 1
        key = self.history.identify(1, changed)
        self.assertIsNotNone(key)
        self.history.recorded(key)
        self.assertIsNone(self.history.identify(1, self.frame.copy()))

    def test_independent_cameras_sessions_and_shapes(self):
        self.history.recorded(self.history.identify(1, self.frame))
        self.assertIsNotNone(self.history.identify(2, self.frame))
        self.assertIsNotNone(FrameHistory().identify(1, self.frame))
        self.assertIsNotNone(self.history.identify(1, self.frame.reshape(8, 5, 3)))

    def test_failed_attempt_can_retry_and_pixels_are_released(self):
        pending = self.history.identify(1, self.frame)
        self.assertEqual(self.history.identify(1, self.frame.copy()), pending)
        self.history.recorded(pending)
        reference = weakref.ref(self.frame)
        del self.frame
        self.assertIsNone(reference())

    def test_camera_copy_is_not_a_second_observation(self):
        first, _ = self.history.inspect(1, self.frame, 1)
        self.history.recorded(first)
        for point in (1, 2, 6):
            self.assertEqual(self.history.inspect(2, self.frame.copy(), point), (None, (1, 1)))
        changed = self.frame.copy()
        changed[0,0,0] ^= 1
        self.assertIsNotNone(self.history.inspect(2, changed, 2)[0])

    def test_distinct_zones_only_allowed_at_same_checkpoint(self):
        left, right = (0,0,4,5), (4,0,8,5)
        key, _ = self.history.inspect(1, self.frame, 1, [left])
        self.history.recorded(key)
        second, _ = self.history.inspect(2, self.frame, 1, [right, left])
        self.assertIsNotNone(second)
        self.history.recorded(second)
        self.assertEqual(self.history.inspect(3, self.frame, 1, [left, right]), (None,(2,1)))
        self.assertIsNone(self.history.inspect(4, self.frame, 2, [right])[0])
        self.assertIsNotNone(FrameHistory().inspect(1, self.frame, 2)[0])

    def test_failed_camera_does_not_consume_other_view(self):
        self.history.inspect(1, self.frame, 1)
        key, previous = self.history.inspect(2, self.frame, 1)
        self.assertIsNotNone(key)
        self.assertIsNone(previous)

    def test_clock_and_recompression_warn_without_rejecting(self):
        import cv2
        base = np.random.default_rng(56).integers(0, 256, (480,640,3), dtype=np.uint8)
        base = cv2.GaussianBlur(base, (17,17), 3)
        cv2.rectangle(base, (100,100), (380,320), (240,240,240), -1)
        self.assertIsNone(self.history.compare_scene(1, 1, base))
        stamped = base.copy()
        cv2.putText(stamped, "09:30", (8,35), 0, 1, (255,255,255), 2)
        self.assertEqual(self.history.compare_scene(1, 2, stamped), 1)
        encoded = cv2.imencode(".jpg", base, [cv2.IMWRITE_JPEG_QUALITY, 80])[1]
        jpeg = cv2.imdecode(encoded, cv2.IMREAD_COLOR)
        self.assertEqual(self.history.compare_scene(1, 3, jpeg), 2)
        self.assertIsNone(self.history.compare_scene(2, 4, jpeg))
        moved = base.copy()
        moved[150:174,150:174] = 0
        self.assertIsNone(self.history.compare_scene(1, 4, moved))
        self.assertEqual(self.history.compare_scene(1, 5, base), 3)
        self.assertIsNone(self.history.compare_scene(1, 6, base[:460]))
        self.assertIsNone(self.history.compare_scene(1, 7, np.zeros_like(base)))

    def test_scene_memory_bounded_without_keeping_full_images(self):
        frame = np.zeros((320,480,3), dtype=np.uint8)
        frame[100:200] = 210
        source = weakref.ref(frame)
        for point in range(1,15):
            self.history.compare_scene(1, point, frame)
        self.assertEqual(len(self.history._recent[1]), 8)
        self.assertEqual(sum(gray.nbytes for _,_,gray in self.history._recent[1]), 43008)
        del frame
        self.assertIsNone(source())
