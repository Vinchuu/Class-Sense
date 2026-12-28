import sys
from pathlib import Path
import unittest
from unittest.mock import Mock, patch
from weakref import ref
import cv2
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from core.cameras import detect
from core.preview import PreviewGrid, framing_rows


class PreviewTests(unittest.TestCase):
    def test_single_camera_does_not_obscure_top_row(self):
        frame = np.full((270,480,3), 42, np.uint8)
        grid = PreviewGrid()
        grid.update(1, {1:frame}, (480,270))
        np.testing.assert_array_equal(grid.canvas, frame)
        grid.update(2, {1:frame}, (960,270))
        self.assertFalse(np.array_equal(grid.canvas[:32,:480], frame[:32]))
        self.assertTrue((frame == 42).all())

    def test_reuse_and_resize(self):
        grid = PreviewGrid()
        frames = {1:np.ones((200,300,3),np.uint8),2:np.ones((120,200,3),np.uint8)}
        with patch("core.preview.cv2.resize",wraps=cv2.resize) as resize:
            self.assertTrue(grid.update(2,frames,(800,400)))
            self.assertFalse(grid.update(2,frames,(800,400)))
            self.assertTrue(grid.update(2,frames,(820,400)))
            self.assertEqual(resize.call_count,2)
            canvas = grid.canvas
            frames[2] = frames[2].copy()
            self.assertTrue(grid.update(2,frames,(820,400)))
            self.assertEqual(resize.call_count,3)
            self.assertIs(canvas,grid.canvas)

    def test_disconnect_and_return(self):
        grid = PreviewGrid()
        frames = {i:np.full((80,80,3),i,np.uint8) for i in (1,2,3)}
        grid.update(3,frames,(500,500))
        self.assertEqual(grid.canvas[125,720,0],2)
        previous = ref(frames.pop(2))
        self.assertIsNone(previous())
        self.assertTrue(grid.update(3,frames,(500,500)))
        self.assertEqual(grid.canvas[125,720,0],0)
        self.assertEqual(grid.canvas[400,240,0],3)
        self.assertTrue(grid.update(3,{},(500,500)))
        self.assertIsNone(grid.canvas)
        self.assertTrue(grid.update(1,{1:frames[1]},(500,500)))
        self.assertEqual(grid.canvas.shape,(270,480,3))
        grid.clear()
        self.assertFalse(grid.sources)
        self.assertIsNone(grid.canvas)

    def test_redundant_zones(self):
        frame = np.zeros((600,1000,3),np.uint8)
        zones = [(0,0,100,100),(25,25,50,50),(25,25,50,50),(0,0,1,1)]
        model = Mock()
        model.get.return_value = []
        detect(model,frame,True,zones)
        self.assertEqual(model.get.call_count,2)
        self.assertEqual(model.get.call_args.args[0].shape,(300,500,3))
        results = {1:(frame,2,2)}
        self.assertIn("1 of 4",next(framing_rows(1,results,True,{1:zones}))[1])
        self.assertIn("Zones off",next(framing_rows(1,results,False,{1:zones}))[1])
        self.assertIn("4 automatic",next(framing_rows(1,results,True))[1])

    def test_camera_details(self):
        image = np.zeros((100,200,3),np.uint8)
        rows = list(framing_rows(4,{1:(image,3,4),2:(image,0,0),4:(image,2,2)}))
        self.assertEqual([ok for _,_,ok in rows],[False,False,False,True])
        self.assertIn("3 of 4",rows[0][1])
        self.assertIn("No faces",rows[1][1])
        self.assertIn("Offline",rows[2][1])
        self.assertIn("200 × 100",rows[3][1])
