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

    def test_new_rival_blocks_old_suggestion_without_overwriting_update(self):
        from tempfile import TemporaryDirectory
        import cv2
        import numpy as np
        from core.registry import Registry, Student
        with TemporaryDirectory() as folder:
            reg = Registry(Path(folder) / "test.sqlite")
            owner = Student.create("1", "First", "A")
            v = np.eye(1, 512, dtype=np.float32)[0]
            rival = .8*v + .6*np.roll(v, 1)
            jpg = cv2.imencode(".jpg", np.zeros((100, 100, 3), np.uint8))[1].tobytes()
            reg.enroll(owner, [(jpg, v)] * 5)
            reg.approve(owner.student_id, v)
            reg.enroll(Student.create("2", "Second", "A"), [(jpg, rival)] * 5)
            with self.assertRaisesRegex(ValueError, "too close"):
                reg.approve(owner.student_id, rival)
            np.testing.assert_array_equal(reg.gallery()[1][owner.student_id][0], v)

    def test_adaptive_suggestions_require_clean_separated_evidence(self):
        import numpy as np
        from types import SimpleNamespace
        from face_recognition_module import FaceRecognitionModule
        vector = np.array([.8, .6])
        engine = SimpleNamespace(originals={"a": [np.array([1., 0.])]*5}, recent={},
                                 db=SimpleNamespace(candidates=lambda batch: [[("a", .8)]]*len(batch)))
        trial = Lecture("test", ("a",), Policy(), "", [
            Capture("", [Detection((), "a", .8, "strong", sample=vector)], None,
                    checkpoint=i+1, metrics={"elapsed_s": t}) for i, t in enumerate((0, 59))])
        def suggestions():
            return list(FaceRecognitionModule.suggestions.__wrapped__(engine, trial))
        self.assertFalse(suggestions())
        trial.captures[1].metrics["elapsed_s"] = 60
        self.assertEqual(len(suggestions()), 1)
        trial.captures[1].detections[0].spoof = .9
        self.assertFalse(suggestions())

    def test_confidence_is_monotone_and_fitted_without_evaluation_pairs(self):
        from core.attendance import reliability
        fit = dict(genuine=[.4, .8], impostor=[.1, .5])
        rates, score, baseline, n = reliability(fit, dict(genuine=[.8], impostor=[.1]))
        self.assertEqual(rates, sorted(rates))
        self.assertEqual(rates[4:6], [.5, .5])
        self.assertEqual((score, baseline, n), (0, .25, 2))
        other, error, _, _ = reliability(fit, dict(genuine=[.1], impostor=[.8]))
        self.assertEqual(other, rates)
        self.assertEqual(error, 1)

    def test_camera_disagreement_holds_one_vote_but_keeps_clean_consensus(self):
        for cameras, guarded, expected in [(2, True, "Review"), (3, True, "Present"),
                                            (2, False, "Present")]:
            trial = Lecture("test", ("a",), Policy(), "", guarded_timing=guarded, roster_check=True)
            views = [Capture("", [Detection((), "a", .78, "roster conflict" if i == 1 else "strong",
                                            sample=object())], None, i, 1, {"elapsed_s": 0})
                     for i in range(1, cameras+1)]
            trial.reconcile_cameras(views)
            trial.append_checkpoint(views)
            self.assertEqual(trial.results()["a"], expected)
            self.assertEqual(trial.counts()["a"], int(expected == "Present"))
            if expected == "Review":
                self.assertIsNone(views[1].detections[0].sample)
                self.assertEqual(views[1].detections[0].decision, "camera conflict")
