"""Day 20 safety checks using isolated data."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from core.attendance import Capture, Detection, Lecture, Policy


class EvidenceTests(unittest.TestCase):
    def test_ambiguity_is_symmetric_but_never_an_observation(self):
        def frame(point, a, b, camera=1, spoof=None):
            return Capture("", [Detection((), a, .61, "ambiguous", spoof=spoof, rival=b)],
                           None, camera, point)
        trial = Lecture("test", ("a", "b"), Policy(), "", [
            frame(1, "a", "b"), frame(1, "b", "a", 2), frame(2, "a", "b", spoof=.9)])
        self.assertFalse(trial.repeated_pairs())
        trial.captures.append(frame(3, "b", "a"))
        self.assertEqual(trial.repeated_pairs(), {("a", "b"): 2})
        self.assertFalse(trial.counts())
