import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

import cv2
import numpy as np
from docx import Document

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"src"))
from core.attendance import Lecture, Policy, Detection, Capture
from core.presentation import PresentationCheck
from report_generator import ReportGenerator


class Day21(TestCase):
    def test_partial_failure_and_retry(self):
        check = PresentationCheck()
        image = np.zeros((120,120,3), np.uint8)
        faces = [Detection((0,0,100,100), name, .9, "strong") for name in "ab"]
        session = Mock()
        session.get_inputs.return_value = [Mock()]
        session.run.side_effect = [[np.array([.05,.95])], [np.array([np.nan,0])],
                                   [np.array([.9,.1])], [np.array([.9,.1])]]
        with patch("core.presentation.ort.InferenceSession", return_value=session), \
             patch("core.presentation.monotonic", side_effect=[10,10,11,40]):
            with self.assertLogs(level="ERROR"):
                self.assertEqual(check.check(image, faces), "Partial")
            self.assertTrue(faces[0].flagged)
            self.assertEqual(check.check(image, faces), "Unavailable")
            self.assertTrue(all(f.spoof is None for f in faces))
            self.assertEqual(check.check(image, faces), "Checked")

    def test_teacher_receives_warning_in_both_formats(self):
        image = cv2.imencode(".jpg", np.zeros((120,120,3), np.uint8))[1].tobytes()
        trial = Lecture("Demo", ("a",), Policy(), "09:00", live=True)
        for i, status in enumerate(("Checked","Unavailable","Partial","Checked"), 1):
            face = Detection((0,0,100,100), "a", .9, "strong", spoof=.97 if i == 1 else None)
            trial.captures.append(Capture("09:01", [face], image, 1, i, {"screening":status}))
        with TemporaryDirectory() as work, patch("report_generator.REPORTS_DIR", Path(work)):
            doc, txt = ReportGenerator().lecture_report(trial, "10:00")
            for text in (Path(txt).read_text(encoding="utf8"), " ".join(p.text for p in Document(doc).paragraphs)):
                self.assertIn("possible photo", text)
                self.assertIn("screening unavailable", text)
                self.assertIn("screening incomplete", text)
        self.assertEqual(trial.results()["a"], "Present")

    def test_spare_photo_slot_preserves_a_warning(self):
        from core.report_links import select_photos
        trial = Lecture("Demo", ("a",), Policy(), "09:00")
        for i in range(4):
            face = Detection((), "a", .9, "strong", spoof=.99 if i == 3 else None)
            trial.captures.append(Capture("", [face], None))
        self.assertEqual(select_photos(trial), [1, 2, 4])
        trial.captures[-1].detections[0].spoof = None
        self.assertEqual(select_photos(trial), [1, 2])

    def test_four_shift_reconstruction_is_repeatable(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
        from reconstruction import variants
        crop = np.random.default_rng(41).integers(0,256,(112,112,3),dtype=np.uint8)
        outputs = list(variants(crop, 16))
        self.assertEqual(len(outputs), 5)
        self.assertTrue(all(v.shape == crop.shape for v in outputs))
        np.testing.assert_array_equal(outputs[-1], list(variants(crop,16))[-1])

    def test_frozen_candidate_cannot_tune_on_evaluation(self):
        from core.attendance import conservative_trial
        with TemporaryDirectory() as d:
            path = Path(d)/"pairs.csv"
            prefix = ("split,label,subject_a,subject_b,score\n"
                      "calibration,genuine,a,a,.56\ncalibration,impostor,a,b,.52\n"
                      "evaluation,impostor,c,d,.51\n")
            for score in (.52, .6):
                path.write_text(prefix+f"evaluation,genuine,c,c,{score}\n")
                base, candidate = conservative_trial(path, Policy())
                self.assertEqual(candidate[0], .53)
                self.assertEqual((base[1], candidate[1]), (1, 0))
                self.assertEqual(candidate[3], int(score < .53))
            path.write_text(prefix+"evaluation,genuine,a,a,.9\n")
            with self.assertRaises(ValueError):
                conservative_trial(path, Policy())

    def test_training_versions_use_separate_holdout_and_protect_installed_weights(self):
        import json
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
        from train_stability import publish, ROOT
        rows = []
        for identity in range(5):
            scores = np.linspace(1, .2, 16)
            vectors = np.column_stack([scores, np.sqrt(1-scores**2)])
            features = np.tile(scores[:, None], (1, 9))
            rows.append((identity, ["sim"]*16, features, vectors, vectors))
        with self.assertRaises(ValueError):
            publish(rows, 0, ROOT/"models/quality")
        with TemporaryDirectory() as folder:
            first = publish(rows, 0, folder)
            second = publish(rows, 0, folder)
            self.assertNotEqual(first, second)
            stats = json.loads((first/"experiment.json").read_bytes())["stability"]
            self.assertEqual(stats["holdout_identities"], 1)
            self.assertLess(stats["mae"], stats["constant_mae"])
            self.assertEqual(stats["candidate_sha256"],
                             json.loads((second/"experiment.json").read_bytes())["stability"]["candidate_sha256"])

    def test_missing_model_does_not_block_recognition_or_change_standard_status(self):
        check = PresentationCheck()
        image = np.zeros((120,120,3), np.uint8)
        face = Detection((0,0,100,100), "a", .9, "strong")
        trial = Lecture("Demo", ("a",), Policy(), "09:00",
                        [Capture("09:00", [face], None)], live=True)
        before = trial.assess()
        with patch("core.presentation.ort.InferenceSession", side_effect=OSError("offline")) as loader:
            with self.assertLogs(level="ERROR"):
                self.assertEqual(check.check(image, [face]), "Unavailable")
            self.assertEqual(check.check(image, [face]), "Unavailable")
            loader.assert_called_once()
        self.assertIsNone(face.spoof)
        self.assertEqual(before, trial.assess())

    def test_reconstruction_chart_rejects_invalid_similarity(self):
        from core.study_report import reconstruction_chart
        row = dict(width=16, single_best=.4361, reconstructed=.5951)
        self.assertEqual(reconstruction_chart([row]).count("<meter"), 2)
        with self.assertRaises(ValueError):
            reconstruction_chart([dict(row, reconstructed=float("nan"))])

    def test_simulated_replay_is_not_a_second_observation(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
        from presentation_study import run
        rows = list(run())
        self.assertEqual([r["status"] for r in rows], ["Checked"]*4+["Duplicate frame"])
        self.assertIsNone(rows[-1]["flagged"])

    def test_repeated_flags_count_points_and_never_decide_attendance(self):
        from core.presentation import repeated_warnings, screening_summary
        face = Detection((), "a", .92, "strong", spoof=.93)
        trial = Lecture("Demo", ("a",), Policy(), "", [Capture("", [face], None, i, 1) for i in (1,2)])
        self.assertFalse(repeated_warnings(trial.captures))
        trial.captures.append(Capture("", [face], None, 1, 2))
        self.assertEqual(repeated_warnings(trial.captures), {"a": 2})
        self.assertIn("Repeated warnings", screening_summary(trial.captures))
        self.assertEqual(trial.results()["a"], "Present")

    def test_motion_reconstruction_control(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
        from motion_study import imperfect
        from reconstruction import variants
        crop = np.random.default_rng(42).integers(0,256,(112,112,3),dtype=np.uint8)
        expected = list(variants(crop,16))
        np.testing.assert_array_equal(list(imperfect(crop,16,0,0,3)), expected)
        self.assertFalse(np.array_equal(list(imperfect(crop,16,.75,10,3)), expected))

    def test_version_activation_checksum_and_rollback(self):
        from core.model_versions import state, switch, selected, WEIGHTS
        import json
        from hashlib import sha256
        with TemporaryDirectory() as d:
            run = Path(d)
            root = run/"versions"
            path = run/"stability.npz"
            shapes = [(9,16),(16,8),(8,1)]
            np.savez(path, mean=np.zeros(9), scale=np.ones(9),
                     **{f"w{i}":np.zeros(s) for i,s in enumerate(shapes)},
                     **{f"b{i}":np.zeros(s[1]) for i,s in enumerate(shapes)})
            digest = sha256(path.read_bytes()).hexdigest()
            info = dict(installed=dict(stability_sha256=sha256(WEIGHTS.read_bytes()).hexdigest()),
                        stability=dict(candidate_sha256=digest, beats_installed=True, mae=.1, installed_mae=.2))
            (run/"experiment.json").write_text(json.dumps(info))
            self.assertEqual(switch(root,run),digest)
            self.assertEqual(selected(root).predict(np.zeros((1,9)))[0],0)
            self.assertEqual(switch(root),"bundled")
            self.assertEqual(switch(root),digest)
            path.write_bytes(b"corrupt")
            with self.assertRaises(ValueError):
                switch(root,run)
            self.assertEqual(state(root),[digest,"bundled"])
            (root/(digest+".npz")).write_bytes(b"corrupt")
            with self.assertLogs(level="ERROR"):
                self.assertIsNotNone(selected(root))
            self.assertEqual(switch(root,bundled=True),"bundled")

    def test_investigation_only_lists_present_cases_and_retains_status(self):
        from core.continuity import review_priorities
        trial = Lecture("Trial", ("a","b","c"), Policy(), "")
        for i in (1,2):
            trial.captures.append(Capture("", [Detection((), "a", .6, "adaptive"),
                                               Detection((), "b", .9, "strong"),
                                               Detection((), "c", .4, "ambiguous")], None, 1, i))
        before = trial.assess()
        self.assertEqual(review_priorities(trial, *before), {"a": ("Adaptive match",)})
        self.assertEqual(before, trial.assess())

    def test_crowded_capture_batches_preserve_face_order(self):
        from types import SimpleNamespace
        from threading import RLock
        import face_recognition_module as module
        engine = object.__new__(module.FaceRecognitionModule)
        engine.gallery_lock = engine.lock = RLock()
        engine.app = SimpleNamespace(models={"recognition":None})
        engine.db, engine.recent, engine.stability = Mock(), {}, Mock()
        engine.stability.predict.return_value = np.linspace(.1,.9,25)
        engine.db.candidates.side_effect = lambda vectors, roster: [[(str(int(v[0])),.6)] for v in vectors]
        image = np.random.default_rng(7).integers(0,255,(112,112,3),dtype=np.uint8)
        faces = [SimpleNamespace(bbox=np.array([5,5,60,60]),kps=np.full((5,2),i),det_score=.95)
                 for i in range(25)]
        batches = []
        def embed(model, crops):
            batches.append(len(crops))
            return [np.full(512,c[0,0,0],dtype=float) for c in crops]
        def crop(image, landmark):
            return np.full_like(image, landmark[0,0])
        trial = Lecture("test", tuple(map(str,range(25))), Policy(),"")
        with patch.object(module,"detect",return_value=faces), patch.object(module,"norm_crop",side_effect=crop), \
             patch.object(module,"embed_crops",side_effect=embed):
            view,_ = engine.observe(image,trial,"")
        self.assertEqual(batches,[12,12,1])
        self.assertEqual(tuple(f.student for f in view.detections),trial.roster)
        self.assertEqual(view.detections[-1].stability,.9)

    def test_exposure_shift_still_warns_but_local_motion_is_preserved(self):
        from core.frame_history import FrameHistory
        image = np.zeros((320,480,3),np.uint8)
        image[:160] = 120
        for shift in (8, -8):
            history = FrameHistory()
            original = image+30
            history.compare_scene(1,1,original)
            shifted = cv2.add(original, (shift,)*3)
            self.assertEqual(history.compare_scene(1,2,shifted), 1)
            shifted[110:144,70:140] = 10
            self.assertIsNone(history.compare_scene(1,3,shifted))
            self.assertIsNone(history.compare_scene(2,4,original))
