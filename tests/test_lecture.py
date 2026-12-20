"""Regression checks for the lecture decision policy."""
import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from core.attendance import Capture, Detection, Lecture, Policy


class LectureTest(unittest.TestCase):
    def setUp(self):
        self.lecture = Lecture("Math", ("A", "B"), Policy(), "09:00")

    def observe(self, ranked):
        name, score, decision = self.lecture.policy.decide(ranked)
        face = Detection((), name, score, decision)
        self.lecture.captures.append(Capture("09:05", [face], b""))

    def test_close_candidates_do_not_confirm(self):
        for _ in range(3):
            self.observe([("A", .81), ("B", .80)])
        self.assertEqual(self.lecture.results()["A"], "Review")
        self.assertEqual(self.lecture.counts()["A"], 0)

    def test_later_misses_do_not_erase_evidence(self):
        self.observe([("A", .55)])
        self.assertEqual(self.lecture.results()["A"], "Review")
        self.observe([("A", .58)])
        self.observe([])
        self.assertEqual(self.lecture.results(), {"A": "Present", "B": "Not detected"})
        self.assertEqual(self.lecture.counts()["A"], 2)

    def test_strong_and_unknown(self):
        self.observe([("A", .78)])
        self.observe([("B", .12)])
        self.assertEqual(self.lecture.results(), {"A": "Present", "B": "Not detected"})

    def test_invalid_settings(self):
        with self.assertRaises(ValueError):
            Policy(review=.7)
        with self.assertRaises(ValueError):
            Lecture("Math", (), Policy(), "09:00")


if __name__ == "__main__":
    unittest.main()
