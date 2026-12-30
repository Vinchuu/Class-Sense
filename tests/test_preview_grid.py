import sys
from pathlib import Path
import unittest
from unittest.mock import Mock, patch
from weakref import ref
import cv2
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from core.cameras import detect
from threading import Event
from core.preview import PreviewGrid, framing_rows, run_framing


class PreviewTests(unittest.TestCase):
    def test_camera_failures_are_isolated_and_redacted(self):
        engine = Mock()
        frame = np.zeros((12, 12, 3), np.uint8)
        engine.framing.side_effect = [ValueError("secret stream"), (frame, 1, 1, {})]
        with self.assertLogs("core.preview", level="WARNING") as logs:
            results, failed = run_framing(engine, {1:frame, 2:frame, 3:frame.copy()}, False, {}, Event())
        self.assertEqual(failed, {1, 2})
        self.assertEqual(list(results), [3])
        self.assertNotIn("secret", str(logs.output))
        rows = list(framing_rows(4, results, failed=failed))
        self.assertIn("failed", rows[0][1])
        self.assertIn("Offline", rows[-1][1])
        self.assertTrue(rows[2][2])
        self.assertEqual(engine.framing.call_count, 2)

    def test_zone_changes_do_not_share_detection_results(self):
        engine = Mock()
        frame = np.zeros((24, 24, 3), np.uint8)
        run_framing(engine, {1:frame, 2:frame}, True, {2:[[0,0,50,50]]}, Event())
        self.assertEqual(engine.framing.call_count, 2)

    def test_stopping_preview_skips_remaining_work(self):
        event = Event()
        engine = Mock()
        def stop(*args, **kwargs):
            event.set()
            return (args[0], 0, 0, {})
        engine.framing.side_effect = stop
        frames = {i: np.zeros((12,12,3),np.uint8) for i in range(1, 5)}
        results, failed = run_framing(engine, frames, False, {}, event)
        self.assertEqual(list(results), [1])
        self.assertFalse(failed)
        self.assertEqual(engine.framing.call_count, 1)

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

    def test_balanced_vga_keeps_fast_and_custom_modes_separate(self):
        from core.cameras import zone_rectangles
        frame = np.zeros((480,640,3), np.uint8)
        self.assertEqual(len(list(zone_rectangles(frame.shape, []))), 4)
        self.assertEqual(list(zone_rectangles(frame.shape, [(0,0,50,50)])), [(0,0,320,240)])
        model = Mock()
        model.get.return_value = []
        detect(model, frame, False, [])
        self.assertEqual(model.get.call_count, 1)
        detect(model, frame, True, [])
        self.assertEqual(model.get.call_count, 6)
        from types import SimpleNamespace
        # A small face available only in the lower-right tile.
        frame[211,281] = 255
        model.get.side_effect = lambda crop: [
            SimpleNamespace(bbox=np.array([30,40,46,56]), det_score=.82)
        ] if crop[0,0,0] else []
        found = detect(model, frame, True, [])
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].bbox.tolist(), [311,251,327,267])

    def test_nested_boxes_and_invalid_runner_up(self):
        from core.attendance import Policy
        from types import SimpleNamespace
        points = np.array([[42,42],[58,42],[51,51],[44,58],[56,58]])
        def face(box, score, landmarks):
            return SimpleNamespace(bbox=np.array(box), det_score=score, kps=landmarks)
        model = Mock()
        model.get.side_effect = [[face([20,20,80,80], .95, points)],
                                 [face([35,35,65,65], .9, points+1),
                                  face([80,35,110,65], .8, points+[45,0])]]
        found = detect(model, np.zeros((200,240,3), np.uint8), True, [(0,0,50,50)])
        self.assertEqual([f.det_score for f in found], [.95, .8])
        for runner in [("A", .1), ("B", float("nan"))]:
            self.assertEqual(Policy().decide([("A", .89), runner])[2], "ambiguous")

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

    def test_camera_configuration_tips_round_trip(self):
        from core.preview import configuration_tip
        from core.cameras import parse_zones
        from core.regions import LABELS
        for cell in LABELS:
            args = (2, (720,1280,3), {cell:{"small":2}})
            tip = configuration_tip(*args, False, [])
            line = tip.split("zone ")[1].rstrip(".")
            zones = parse_zones(line, 2)[2]
            self.assertIn("Switch to Balanced", configuration_tip(*args, False, zones))
            self.assertIn("higher resolution", configuration_tip(*args, True, zones))
        self.assertFalse(configuration_tip(1, (720,1280), {"A1":{"dark":1}}, False, []))

    def test_camera_details(self):
        image = np.zeros((100,200,3),np.uint8)
        rows = list(framing_rows(4,{1:(image,3,4),2:(image,0,0),4:(image,2,2)}))
        self.assertEqual([ok for _,_,ok in rows],[False,False,False,True])
        self.assertIn("3 of 4",rows[0][1])
        self.assertIn("No faces",rows[1][1])
        self.assertIn("Offline",rows[2][1])
        self.assertIn("200 × 100",rows[3][1])
