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

    def test_detail_retry_requires_agreement_and_prior_direct_evidence(self):
        import numpy as np
        from types import SimpleNamespace
        from threading import RLock
        from unittest.mock import patch, Mock
        import face_recognition_module as module
        engine = object.__new__(module.FaceRecognitionModule)
        engine.lock = engine.gallery_lock = RLock()
        engine.app = SimpleNamespace(models={"recognition": None})
        engine.recent, engine.stability = {}, None
        engine.screen = Mock()
        engine.screen.check.return_value = "Checked"
        engine.db = Mock()
        image = np.random.default_rng(40).integers(0, 110, (112, 112, 3), dtype=np.uint8)
        original = image.copy()
        vector = np.ones(512)
        raw = [[("a", .48)]]
        for prior, other, expected in [("adaptive", "a", "review"), ("probable", "b", "review"),
                                       ("probable", "a", "probable")]:
            trial = Lecture("test", ("a", "b"), Policy(), "", live=True, guarded_timing=True,
                            retry_mirror=True, balanced=True)
            trial.captures.append(Capture("", [Detection((), "a", .56, prior)], None, 1, 1,
                                          {"elapsed_s": 0}))
            engine.db.candidates.side_effect = [raw, raw, raw, [[("a", .8)], [(other, .72)]]]
            face = SimpleNamespace(bbox=np.array([8, 8, 60, 60]), kps=np.ones((5, 2)), det_score=.94)
            with patch.object(module, "detect", return_value=[face]), \
                 patch.object(module, "norm_crop", return_value=image), \
                 patch.object(module, "embed_crops", side_effect=lambda _, crops: [vector for _ in crops]):
                capture, _ = engine.observe(image, trial, "", checkpoint=2)
            d = capture.detections[0]
            self.assertEqual(d.decision, expected)
            self.assertIsNone(d.sample)
            self.assertEqual(capture.metrics["retries_detail"], int(prior == "probable"))
            if expected == "probable":
                self.assertEqual(d.original_score, .48)
                capture.metrics["elapsed_s"] = 60
                trial.captures.append(capture)
                self.assertEqual(trial.results()["a"], "Present")
            np.testing.assert_array_equal(image, original)

    def test_paired_regression_and_alarm_direction(self):
        import json
        from copy import deepcopy
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
        from attendance_regression import run, regressions, BASELINE
        expected = json.loads(BASELINE.read_bytes())
        actual = run()
        self.assertEqual(set(actual), {"single_camera", "two_cameras", "reconciled"})
        self.assertEqual(set(actual), set(expected))
        self.assertEqual(list(regressions(actual, expected)), [])
        for row in actual.values():
            self.assertEqual(row["true_marks"] + row["present_review"] + row["present_undetected"], 1600)
            self.assertEqual(row["false_marks"] + row["absent_review"] + row["absent_undetected"], 400)
        worse = deepcopy(actual)
        for field, step in (("false_marks", 1), ("true_marks", -1), ("present_undetected", 1)):
            worse["reconciled"][field] += step
        self.assertEqual(len(list(regressions(worse, actual))), 3)

    def test_identical_enrollments_cannot_share_adaptations(self):
        import cv2
        import numpy as np
        from tempfile import TemporaryDirectory
        from core.registry import Registry, Student
        with TemporaryDirectory() as folder:
            reg = Registry(Path(folder) / "test.sqlite")
            image = cv2.imencode(".jpg", np.zeros((100, 100, 3), np.uint8))[1].tobytes()
            for key in ("A", "B"):
                reg.enroll(Student(key, "Test", "D", key), [(image, np.ones(512))] * 5)
            for key in ("A", "B"):
                with self.assertRaisesRegex(ValueError, "too close"):
                    reg.approve(key, np.ones(512))
            self.assertFalse(reg.gallery()[1])

    def test_transitions_require_one_to_one_adjacent_camera_views(self):
        from core.continuity import transitions
        def view(i, student, camera=1):
            face = Detection((50, 50, 100, 100), student, .71, "strong")
            return Capture("", [face], None, camera, i, {"resolution": "640 x 480"})
        lecture = Lecture("test", ("a", "b"), Policy(), "", [
            view(1, "a"), view(2, "b"), view(2, "a", 2), view(4, "a")])
        before = lecture.assess()
        self.assertEqual(set(transitions(lecture)), {(2, 1, 1)})
        self.assertEqual(lecture.assess(), before)
        lecture.captures[0].detections *= 2
        self.assertFalse(transitions(lecture))

    def test_drift_requires_a_sustained_drop_and_preserves_originals(self):
        import numpy as np
        from core.quality import stable_updates
        from core.analysis import gallery_advice
        from face_recognition_module import FaceRecognitionModule
        engine = object.__new__(FaceRecognitionModule)
        anchor = np.eye(1, 512, dtype=np.float32)[0]
        def probe(s):
            return s*anchor + np.sqrt(1-s*s)*np.roll(anchor, 1)
        refs = [anchor]*5
        samples = [anchor]*3 + [probe(.68)]*3
        engine.originals, engine.recent = {"a": refs}, {"a": samples}
        self.assertEqual(len(stable_updates(refs, samples[:-1], Policy())), 5)
        self.assertEqual(len(stable_updates(refs, samples, Policy())), 3)
        self.assertIn("3 updates", gallery_advice(refs, samples, Policy()))
        self.assertEqual(engine.resolve(probe(.45), Policy(), [("a", .45)])[2], "review")
        self.assertEqual(engine.resolve(anchor, Policy(), [("a", .98)])[2], "strong")
        self.assertEqual(len(engine.recent["a"]), 6)
        self.assertEqual(len(stable_updates(refs, samples+[anchor], Policy())), 4)

    def test_region_changes_are_private_hints_only(self):
        from core.continuity import region_changes
        def view(i, box, kind, camera=1):
            return Capture("", [Detection(box, "a", .73 if kind == "strong" else .56, kind)],
                           None, camera, i, {"resolution": "640 x 480"})
        left, right = (10, 10, 40, 40), (500, 10, 530, 40)
        lecture = Lecture("test", ("a",), Policy(), "",
                          [view(i, left, "strong") for i in range(1, 4)])
        lecture.captures.extend([view(4, right, "probable"), view(4, right, "probable", 2),
                                 view(5, right, "strong"), view(6, right, "probable")])
        before = lecture.assess()
        self.assertEqual(set(region_changes(lecture)), {(4, 1, 1)})
        self.assertEqual(lecture.assess(), before)

    def test_condition_study_validates_complete_pairs(self):
        from core.condition_study import summarize, CONDITIONS, WIDTHS, MODES
        rows = [dict(condition=label, pixels=w, mode=m, matched=int(w >= 40),
                     frame=f"{label}-{w}", outcome="unknown" if w < 40 else "strong")
                for label in CONDITIONS for w in WIDTHS for m in MODES]
        summary = summarize(rows)
        self.assertEqual(summary["Clear"]["Fast"]["matched"], 3)
        self.assertEqual(summary["8 px"]["Balanced"]["total"], 6)
        with self.assertRaises(ValueError):
            summarize(rows[:-1])
        rows[0]["frame"] = "other"
        with self.assertRaises(ValueError):
            summarize(rows)

    def test_coverage_checks_are_bounded_and_camera_specific(self):
        from core.capture_schedule import CaptureSchedule
        plan = CaptureSchedule(0, 3600, 600, coverage_checks=True)
        for i, (seen, usable) in enumerate(((10, 10), (0, 0), (9, 2), (9, 1))):
            t = 600*i
            timing = plan.record_attempt(t)
            views = [Capture("", [], None, camera, i+1, dict(timing, cells=[counts]))
                     for camera, counts in ((1, (10, 9)), (2, (seen, usable)))]
            plan.plan_followup(views, {}, {})
            self.assertIsNone(plan.extra_attempt(t+75, {1: 1}))
            result = plan.extra_attempt(t+76, {1: 1, 2: 2})
            if i in (1, 2):
                frames, info = result
                self.assertEqual(frames, {2: 2})
                self.assertEqual(info["followup"], "Coverage retry")
                self.assertIsNone(info["scheduled_s"])
            else:
                self.assertIsNone(result)
            self.assertEqual(plan.due, t+600)
        self.assertEqual(plan.coverage_used, 2)

    def test_coverage_retry_disabled_and_partial_outage_priority(self):
        from core.capture_schedule import CaptureSchedule
        for enabled in (True, False):
            plan = CaptureSchedule(0, 3600, 600, followups=enabled, coverage_checks=enabled)
            view = Capture("", [], None, 1, 1, dict(plan.record_attempt(0), cells=[[10, 1]]))
            plan.plan_followup([view], {}, {}, missing=[2])
            result = plan.extra_attempt(75, {1: 1, 2: 2})
            if enabled:
                self.assertEqual(result[0], {2: 2})
                self.assertEqual(result[1]["followup"], "Camera recovery")
            else:
                self.assertIsNone(result)
            self.assertEqual(plan.coverage_used, 0)

    def test_research_report_is_offline_and_keeps_trials_distinct(self):
        import json
        from core.study_report import render
        root = Path(__file__).resolve().parents[1] / "research"
        cameras = json.loads((root / "attendance-regression.json").read_bytes())
        images = json.loads((root / "condition-study.json").read_bytes())
        page = render(cameras, images, [])
        self.assertEqual(page.count("<table>"), 3)
        self.assertEqual(page.count("<meter "), 58)
        self.assertIn("1,556 / 1,600", page)
        self.assertNotIn("https://", page)
        self.assertIn("Regression detected", render(cameras, images, ["failed"]))
        images["Clear"]["Fast"]["matched"] = 20
        with self.assertRaises(ValueError):
            render(cameras, images, [])
