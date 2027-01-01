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
