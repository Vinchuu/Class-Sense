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
