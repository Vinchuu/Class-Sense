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
