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
