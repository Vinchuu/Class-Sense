import sys
from pathlib import Path
import unittest
from unittest.mock import Mock
from collections import namedtuple

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from core.cameras import detect

Face = namedtuple("Face", "bbox kps det_score")


def face(x, y, side=18, score=.81):
    points = np.array([[4, 4], [12, 4], [8, 8], [5, 12], [11, 12]]) + [x, y]
    return Face(np.array([x, y, x+side, y+side]), points, score)


class DenseTests(unittest.TestCase):
    def test_fragment_does_not_hide_usable_small_face(self):
        model = Mock()
        model.get.side_effect = [[face(12, 12, 11, .95)], [face(10, 10, 15)]]
        result = detect(model, np.zeros((200, 200, 3), np.uint8), True, [(0, 0, 50, 50)])
        self.assertEqual([f.det_score for f in result], [.81])

    def test_dense_tiles_prioritize_small_faces_and_limit_work(self):
        from core.cameras import dense_tiles
        group = [face(i*25, 5) for i in range(4)] + [face(i*25+480, 350) for i in range(5)]
        shape = (480, 640, 3)
        normal = dense_tiles(shape, group, False)
        self.assertEqual(len(normal), 2)
        self.assertGreater(normal[0][0], 400)
        self.assertEqual(dense_tiles(shape, group, True), normal[:1])
        self.assertFalse(dense_tiles(shape, group[:2], False))
        self.assertFalse(dense_tiles(shape, [face(10, 10, 60)]*4, False))

    def test_supplemental_pass_recovers_only_new_boxes(self):
        frame = np.zeros((480, 640, 3), np.uint8)
        base = [face(10+i*30, 20) for i in range(3)]
        model = Mock(detail_ids=set())
        model.get.side_effect = [base, [], [], [], [], [face(10, 20, score=.98), face(120, 20)]]
        found = detect(model, frame, True, [])
        self.assertEqual(len(found), 4)
        self.assertIs(found[0], base[0])
        self.assertEqual(model.detail_ids, {id(found[-1])})
        model.get.side_effect = [base, []]
        self.assertEqual(len(detect(model, frame, True, [(0,0,50,50)])), 3)

    def test_large_nested_duplicate_requires_all_five_landmarks(self):
        from core.cameras import distinct_landmarks
        points = np.array([[30,30],[70,30],[50,50],[35,70],[65,70]])
        outer = Face(np.array([0,0,120,120]), points, .9)
        inner = Face(np.array([24,24,80,80]), points+3, .82)
        near = inner._replace(kps=points+3)
        near.kps[0,0] += 4
        kept = list(distinct_landmarks([outer, inner, near]))
        self.assertEqual([id(f) for f in kept], [id(outer), id(near)])

    def test_empty_hd_frame_only_probes_textured_areas(self):
        from core.cameras import fallback_tiles
        frame = np.zeros((1080, 1920, 3), np.uint8)
        self.assertFalse(fallback_tiles(frame, False))
        frame[:360, :640] = np.random.default_rng(71).integers(256, size=(360,640,3), dtype=np.uint8)
        self.assertEqual(fallback_tiles(frame, True), [(0,0,640,360)])

    def test_extra_pass_failure_preserves_ordinary_matches(self):
        frame = np.zeros((480, 640, 3), np.uint8)
        base = [face(10+i*30, 20) for i in range(3)]
        model = Mock()
        model.get.side_effect = [base, [], [], [], [], RuntimeError("model unavailable")]
        with self.assertLogs("core.cameras", level="WARNING"):
            self.assertEqual(len(detect(model, frame, True, [])), 3)

    def test_placement_requires_repeated_occupied_regions(self):
        from core.regions import placement_tip
        view = {"point": 1, "region_quality": {"A1": {"seen": 6, "small": 1, "distant": 2}}}
        self.assertFalse(placement_tip([view]*5))
        frames = [dict(view, point=i) for i in range(1, 4)]
        self.assertIn("left seats", placement_tip(frames))
        view["region_quality"]["C4"] = {"seen": 2, "distant": 2}
        self.assertIn("two cameras", placement_tip(frames))
        self.assertFalse(placement_tip([{}, {"point": 1}]))

    def test_supplemental_detection_cannot_confirm_alone(self):
        from threading import RLock
        from types import SimpleNamespace
        from unittest.mock import patch
        import face_recognition_module as module
        from core.attendance import Lecture, Policy
        engine = object.__new__(module.FaceRecognitionModule)
        engine.lock = engine.gallery_lock = RLock()
        engine.app = SimpleNamespace(models={"recognition": None})
        engine.recent, engine.stability = {}, None
        engine.db = Mock()
        engine.db.candidates.return_value = [[("a", .91)]]
        image = np.random.default_rng(77).integers(0, 255, (112, 112, 3), dtype=np.uint8)
        trial = Lecture("test", ("a",), Policy(), "", balanced=True)
        def detail(detector, *args):
            region = face(10, 10, 18)
            detector.detail_ids = {id(region)}
            return [region]
        with patch.object(module, "detect", side_effect=detail), \
             patch.object(module, "norm_crop", return_value=image), \
             patch.object(module, "embed_crops", return_value=[np.ones(512)]):
            capture, _ = engine.observe(image, trial, "", checkpoint=1)
        trial.captures.append(capture)
        self.assertEqual(trial.results()["a"], "Review")
        self.assertEqual(capture.metrics["region_quality"]["A1"]["distant"], 1)
        self.assertEqual(capture.detections[0].decision, "probable")
