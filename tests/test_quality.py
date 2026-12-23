"""Safety checks for the experimental stability head and selective mirror retry."""
import sys
from pathlib import Path
import unittest
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from core.quality import features, Stability, second_view
from core.attendance import Policy, Detection, Capture, Lecture


class QualityTest(unittest.TestCase):
    def test_weights_and_batch(self):
        model = Stability()
        row = features(np.zeros((112,112,3),np.uint8),np.ones(512))
        result = model.predict([row,row])
        self.assertEqual(result.shape,(2,))
        self.assertTrue(np.all((result>=0)&(result<=1)))
        self.assertAlmostEqual(result[0],result[1])
        with self.assertRaises(ValueError):
            model.predict([np.full(9,np.nan)])

    def test_preserve_primary_and_ambiguous(self):
        strong = [("A",.8)]
        for case in ([],[("A",.30)],[("A",.46),("B",.44)],[("A",.56)],strong):
            self.assertIsNone(second_view(Policy(),case,strong,strong))

    def test_retry_needs_same_winner_and_margin(self):
        initial = [("A",.48)]
        supported = [("A",.59)]
        for case in ([],[("B",.90)],[("A",.60),("B",.59)],[("A",.46)]):
            self.assertIsNone(second_view(Policy(),initial,case,supported))
            self.assertIsNone(second_view(Policy(),initial,supported,case))

    def test_masked_views_preserve_source_and_hide_lower_texture(self):
        from core.quality import upper_face_views
        crop = np.arange(112*112*3, dtype=np.uint8).reshape(112,112,3)
        original = crop.copy()
        masked, flipped = upper_face_views(crop)
        np.testing.assert_array_equal(crop, original)
        np.testing.assert_array_equal(masked[:67], original[:67])
        self.assertTrue((masked[67:] == 127).all())
        np.testing.assert_array_equal(masked[:,::-1], flipped)

    def test_retry_needs_repeat(self):
        score = second_view(Policy(),[("A",.47)],[("A",.86)],[("A",.73)])
        self.assertEqual(score,.73)
        face = Detection((1,1,80,90),"A",score,"probable",original_score=.47)
        lecture = Lecture("Demo",("A",),Policy(),"09:00")
        lecture.captures.append(Capture("09:01",[face],b"",1,1))
        self.assertEqual(lecture.results()["A"],"Review")
        lecture.captures.append(Capture("09:01",[face],b"",2,1))
        self.assertEqual(lecture.results()["A"],"Review")
        lecture.captures.append(Capture("09:11",[face],b"",1,2))
        self.assertEqual(lecture.results()["A"],"Present")
