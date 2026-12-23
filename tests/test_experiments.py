"""Paired synthetic experiments must preserve the gallery and trial denominators."""
from collections import Counter
from pathlib import Path
from unittest import TestCase
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from core.database import FaceDatabase
from core.experiments import metrics, run_trial
from face_recognition_module import FaceRecognitionModule


class ExperimentTests(TestCase):
    def test_review_and_missed_both_reduce_automatic_recall(self):
        values = metrics(Counter({("present","Present"): 3, ("present","Review"): 1,
                                  ("present","Not detected"): 2, ("absent","Present"): 1,
                                  ("absent","Review"): 4}))
        self.assertEqual((values["precision"],values["recall"],values["f1"]), (.75,.5,.6))
        self.assertEqual(values["absent_review"], 4)

    def test_undefined_and_zero_are_distinct(self):
        empty = metrics(Counter())
        self.assertIsNone(empty["f1"])
        missed = metrics(Counter({("present","Review"): 1}))
        self.assertEqual(missed["f1"], 0)
        self.assertIsNone(missed["precision"])

    def test_same_trials_and_isolated_gallery(self):
        db = FaceDatabase.__new__(FaceDatabase)
        db.data = {"keep": []}
        # Bind via a class so copying redirects resolution to the trial gallery.
        class Trial:
            resolve = FaceRecognitionModule.resolve
        fixture = Trial()
        fixture.db, fixture.recent = db, {"keep": []}
        rows = run_trial(fixture, 403, 100)
        self.assertEqual(rows, run_trial(fixture, 403, 100))
        self.assertEqual(len(rows), 4)
        expanded = run_trial(fixture, 403, 100, expanded=True)
        self.assertEqual(len(expanded), 12)
        validation = run_trial(fixture, 901, 100, variable_visitor=True, validation=True)
        self.assertEqual(len(validation), 9)
        for duration in (1,2,6):
            separate = run_trial(fixture, 901, 100, expanded=True, variable_visitor=True,
                                 visitor_points=duration)
            expected = [dict(visitor_points=duration, **r) for r in separate
                        if r["checkpoints"]==6 and r["gallery"]=="Adaptive"]
            self.assertEqual([r for r in validation if r["visitor_points"]==duration], expected)
        self.assertEqual(rows, [r for r in expanded if r["gallery"] != "Wrong updates"
                                and r["rule"] == "Standard"])
        for trial in expanded:
            if trial["rule"] == "Separated":
                standard = next(r for r in rows if r["checkpoints"] == 6 and r["gallery"] == "Adaptive")
                self.assertLessEqual(trial["false_marks"], standard["false_marks"])
                self.assertLessEqual(trial["true_marks"], standard["true_marks"])
        self.assertEqual(fixture.db.data, {"keep":[]})
        self.assertEqual(fixture.recent, {"keep":[]})
        for row in rows:
            self.assertEqual(row["true_marks"]+row["present_review"]+row["present_undetected"],80)
            self.assertEqual(row["false_marks"]+row["absent_review"]+row["absent_undetected"],20)
        for key in ("true_marks","false_marks","f1"):
            self.assertEqual(rows[0][key],rows[1][key])
