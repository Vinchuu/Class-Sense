"""Safety checks for the experimental stability head and selective mirror retry."""
import sys
from pathlib import Path
import unittest
import cv2
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from core.quality import features, Stability, second_view
from core.attendance import Policy, Detection, Capture, Lecture


def reference_features(crop, raw):
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    low, high = cv2.pyrDown(gray), gray
    return np.array([np.linalg.norm(raw), gray.mean(), gray.std(),
                     np.mean(gray < 15), np.mean(gray > 240),
                     np.log1p(cv2.Laplacian(high,cv2.CV_32F).var()),
                     np.log1p(cv2.Laplacian(low,cv2.CV_32F).var()),
                     np.log1p(cv2.Sobel(high,cv2.CV_32F,1,0).var()),
                     np.log1p(cv2.Sobel(high,cv2.CV_32F,0,1).var())],dtype=np.float32)


class QualityTest(unittest.TestCase):
    def test_crowded_batch_preserves_quality_scores(self):
        rng = np.random.default_rng(950)
        crops = rng.integers(0, 256, (200, 112, 112, 3), dtype=np.uint8)
        crops[0].fill(0)
        crops[1].fill(255)
        raw = rng.normal(size=512).astype("float32")
        expected = np.stack([reference_features(c, raw) for c in crops])
        actual = np.stack([features(c, raw) for c in crops])
        np.testing.assert_allclose(actual, expected, atol=2e-6, rtol=0)
        model = Stability()
        np.testing.assert_allclose(model.predict(actual), model.predict(expected), atol=2e-6, rtol=0)

    def test_recovery_requires_three_close_scores_and_direct_match(self):
        from core.attendance import Detection, Lecture
        from core.quality import check_support
        lecture = Lecture("Class", ("A",), Policy(), "09:00", photo_consensus=True)
        probe = np.array([1., 0.])
        for best, retry, held in ((.55, None, 0), (.72, None, 1), (.55, .45, 1)):
            refs = [np.array([s, np.sqrt(1-s*s)]) for s in [best, .49, .48, .46, .46]]
            face = Detection((), "A", (best+.49+.48)/3, "probable", original_score=retry)
            self.assertEqual(check_support(lecture, [face], [probe], {"A": refs}), held)

    def test_cautious_calibration_respects_limits_and_minimizes_misses_on_ties(self):
        from core.attendance import cautious_cutoff
        curve = [(.45, 2, 20, 0, 20), (.5, 1, 20, 1, 20), (.6, 1, 20, 4, 20), (.65, 0, 20, 6, 20)]
        self.assertEqual(cautious_cutoff(curve, .35, .65), .5)
        with self.assertRaises(ValueError):
            cautious_cutoff(curve, .5, .6)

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

    def test_enrollment_summary_separates_identity_and_photo_quality(self):
        from core.quality import enrollment_summary
        a, b = np.eye(2)
        ratings = [(90, "")]*4 + [(60, "")]
        message = enrollment_summary([a]*5, ratings, Policy())
        self.assertIn("84/100", message)
        self.assertIn("photo 5", message)
        mixed = enrollment_summary([a, b, a, a, a], ratings, Policy())
        self.assertIn("Check identity in photo 2", mixed)

    def test_threshold_trial_selects_before_evaluation(self):
        from core.attendance import threshold_trial, best_cutoff
        from tempfile import TemporaryDirectory
        from pathlib import Path
        with TemporaryDirectory() as work:
            path = Path(work)/"scores.csv"
            rows = ("label,score,split,subject_a,subject_b\n"
                    "genuine,.58,calibration,a,a\nimpostor,.39,calibration,a,b\n"
                    "genuine,.42,evaluation,c,c\nimpostor,.61,evaluation,c,d\n")
            path.write_text(rows)
            curve, held = threshold_trial(path)
            self.assertEqual(best_cutoff(curve), .58)
            self.assertEqual(held, (.58,1,1,1,1))
            path.write_text(rows.replace("c,d","c,B"))
            with self.assertRaisesRegex(ValueError, "one split"):
                threshold_trial(path)

    def test_upper_face_requires_detail_on_both_sides(self):
        from core.quality import upper_face_detail
        crop = np.random.default_rng(9).integers(0, 256, (112,112,3), dtype=np.uint8)
        crop[67:] = 127
        self.assertTrue(upper_face_detail(crop, 20))
        crop[:, :56] = 10
        self.assertFalse(upper_face_detail(crop, 20))
        crop[:, 56:] = 230
        self.assertFalse(upper_face_detail(crop, 20))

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
