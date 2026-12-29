"""Anonymous preflight checks and saved per-camera summaries."""
import json
from pathlib import Path
import sys
from threading import Lock
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"src"))
from core.regions import LABELS, assess, describe, priority, recurring, region_index, summarize
from face_recognition_module import FaceRecognitionModule


class RegionChecks(TestCase):
    def setUp(self):
        self.frame = np.zeros((300,400,3), dtype=np.uint8)
        self.counts = {}

    def check(self, box, reliable=True):
        return assess(self.frame, box, reliable, self.counts, minimum=12, focus_limit=20)[0]

    def test_all_twelve_regions_and_edges(self):
        for i in range(12):
            y, x = divmod(i,4)
            box = (100*x,100*y,100*x+20,100*y+20)
            self.assertEqual(region_index(box,400,300), i)
            self.check(box)
        self.assertEqual(tuple(self.counts), LABELS)
        self.assertEqual(region_index((95,95,105,105),400,300), 5)
        self.assertEqual(region_index((400,300,401,301),400,300), 11)

    def test_size_landmarks_and_soft_light(self):
        box = (5,4,30,26)
        self.assertFalse(self.check((5,4,16,26)))
        self.assertFalse(self.check(box, False))
        self.assertFalse(self.check(box))
        self.frame.fill(255)
        self.assertFalse(self.check(box))
        self.assertEqual(self.counts["A1"], dict(seen=4,small=1,uncertain=1,soft=2,dark=1,bright=1))
        self.assertIn("low detail", describe("A1",self.counts["A1"]))
        self.assertIn("No faces",describe("A2",None))

    def test_lighting_alone_does_not_change_admission(self):
        for base in (0, 220):
            self.frame.fill(base)
            self.frame[:,::2] += 30
            self.assertTrue(self.check((0,0,12,12)))
        self.assertEqual(self.counts["A1"], dict(seen=2,usable=2,dark=1,bright=1))

    def test_priority_and_older_sessions(self):
        self.assertIsNone(priority({}))
        self.assertEqual(summarize([{}, {"cells":[[1,1]]}]), {})
        self.assertEqual(priority({"B3":{"seen":3,"usable":3,"dark":3},
                                   "C1":{"seen":2,"small":2}}), "C1")

    def test_recurrence_needs_distinct_points(self):
        def sample(point, dark):
            return {"point":point, "region_quality":{"B2":{"seen":2,"usable":2,"dark":dark}}}
        self.assertFalse(recurring([sample(1,1)]*6))
        views = [sample(i,1) for i in (1,2,3)] + [sample(4,0)]
        self.assertEqual(recurring(views), {"B2":{"dark":(3,4)}})
        self.assertFalse(recurring(views+[sample(5,0),sample(6,0)]))
        self.assertEqual(summarize(views)["B2"]["seen"],8)

    def test_preview_privacy_and_original_pixels(self):
        engine = FaceRecognitionModule.__new__(FaceRecognitionModule)
        engine.lock, engine.app = Lock(), object()
        face = SimpleNamespace(bbox=np.array([120,125,180,191]),det_score=.95,kps=np.zeros((5,2)))
        with patch("face_recognition_module.detect",return_value=[face]) as detector, \
                patch("face_recognition_module.embed_crops",side_effect=AssertionError("Embedded in preview")):
            marked, passed, total, counts = engine.framing(self.frame,True,[],include_regions=True)
        detector.assert_called_once()
        self.assertEqual((passed,total),(0,1))
        self.assertEqual(json.loads(json.dumps(counts)),{"B2":{"seen":1,"soft":1,"dark":1}})
        self.assertFalse(self.frame.any())
        self.assertTrue(marked.any())

    def test_quality_gate_parity_on_200_crops(self):
        rng = np.random.default_rng(12)
        for i in range(200):
            side = int(rng.integers(4,84))
            sample = rng.integers(0,256,(side,side,3),dtype=np.uint8)
            if i%2:
                sample = cv2.GaussianBlur(sample, (15,15), 3)
            self.frame[:side,:side] = sample
            expected = side >= 12 and FaceRecognitionModule._blur_score(sample) >= 20
            self.assertEqual(self.check((0,0,side,side)),expected)

    def test_fast_summary_matches_independent_detection_count(self):
        from core.analysis import inspect_view
        from core.attendance import Detection
        self.frame[:, ::2] = 240
        faces = []
        for box in ((5, 5, 15, 15), (22, 22, 49, 49), (261, 257, 290, 290)):
            state = "unknown" if self.check(box) else "poor quality"
            faces.append(Detection(box, None, 0, state))
        expected = inspect_view(self.frame, faces)
        measured = inspect_view(self.frame, faces, region_quality=self.counts)
        self.assertEqual(measured.pop("region_quality"), self.counts)
        self.assertEqual(expected, measured)

    def test_comparison_keeps_missing_and_changed_counts_visible(self):
        from core.regions import comparison, review_regions
        before = {"A1":{"seen":2,"dark":2}, "B1":{"seen":1,"small":1}, "C1":{"seen":1}}
        after = {"A1":{"seen":1,"usable":1}, "C1":{"seen":1,"soft":1}}
        self.assertEqual(review_regions(after, before), ["C1","A1","B1"])
        self.assertIn("count changed",comparison("A1",after,before))
        self.assertIn("Previously 1",comparison("B1",after,before))
        self.assertEqual(comparison("A1",after,None),"")

    def test_warning_history_orders_views_and_excludes_identity_fields(self):
        from core.regions import warning_history
        counts = {"seen":1,"usable":1,"dark":1}
        def sample(point):
            return {"point":point, "position":point, "time":str(point), "faces":["private"],
                    "region_quality":{"A1":counts, "B1":{"seen":1,"usable":1}}}
        history = warning_history([sample(8), {"cells":[]}, sample(2)])
        self.assertEqual(history, {"A1":[(2, "2", counts), (8, "8", counts)]})
        self.assertNotIn("private", str(history))

    def test_camera_recommendation_prioritizes_widespread_or_mixed_light(self):
        from core.regions import camera_recommendation
        recurring = {"B3":{"small":(3,4)}, "A1":{"dark":(4,5)}, "C1":{"dark":(3,3)}}
        advice = camera_recommendation(2, recurring)
        self.assertIn("Camera 2", advice)
        self.assertIn("Low light at A1, C1", advice)
        recurring["B3"]["bright"] = (3,4)
        self.assertIn("glare at B3", camera_recommendation(2, recurring))
        self.assertEqual(camera_recommendation(1, {}), "")
