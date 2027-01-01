"""Paired experiments use generated vectors and no local enrollment records."""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from core.paired_trials import split_manifest, check_split, sessions, session_scores, image_scores
from core.analysis import camera_profiles, gallery_advice
from core.attendance import Policy
from core.database import FaceDatabase
from face_recognition_module import FaceRecognitionModule


class ReplayTests(unittest.TestCase):
    def test_identity_and_date_boundaries(self):
        a, b = split_manifest(1,5), split_manifest(2,5)
        check_split(a,b)
        with self.assertRaises(ValueError):
            check_split(a,a)
        b[0]["probe_day"] = 1
        with self.assertRaises(ValueError):
            check_split(a,b)

    def test_outage_late_and_contaminated_replays(self):
        with TemporaryDirectory() as folder:
            engine = FaceRecognitionModule.__new__(FaceRecognitionModule)
            engine.db = FaceDatabase(Path(folder)/"unused")
            rows = list(sessions(engine,1234,20))
            self.assertEqual(rows, list(sessions(engine,1234,20)))
            self.assertEqual(len(rows),80)
            self.assertEqual(sum(r["arrival"] == 4 for r in rows),16)
            self.assertTrue(all(r["original"]=="Not detected" for r in rows if not r["observed"]))
            scores = list(session_scores(rows))
            self.assertEqual(len(scores),12)
            for row in scores:
                self.assertEqual(sum(row[k] for k in ("true_marks","false_marks","present_review",
                    "absent_review","present_undetected","absent_undetected")),20)
                if row["gallery"] == "original":
                    self.assertEqual(row["helped"]+row["harmed"],0)

    def test_image_pairing_and_retry_cost(self):
        rows = [dict(width=40, condition="Dim", frame="same", mode=m, mirror=r, positive=p,
                     retries=int(r), latency_ms=30+4*r, status="Review", counted=r, process_peak_mib=80)
                for m in ("Fast","Balanced") for r in (False,True) for p in (True,False)]
        scores = list(image_scores(rows))
        self.assertEqual(scores[1]["paired_delta_ms"],4)
        self.assertEqual(scores[1]["added_correct"],1)
        self.assertEqual(scores[1]["added_incorrect"],1)
        from core.paired_report import report
        page = report(scores, [], [{"model":"a<b", "probes":12, "mae":.1}])
        self.assertIn("a&lt;b",page)
        self.assertIn("Simulation only",page)
        self.assertIn("Balanced",page)
        self.assertNotIn("https://",page)
        rows[-1]["frame"] = "other"
        with self.assertRaises(ValueError):
            list(image_scores(rows))

    def test_profile_ignores_missing_but_keeps_empty_frames(self):
        view = dict(camera=1, similarity_bins=[0,1,2,0,3], counted_students=4)
        groups = camera_profiles([view,dict(camera=2),dict(view,counted_students=0,similarity_bins=[0]*5)])
        self.assertEqual(list(groups),[1])
        self.assertEqual((groups[1]["matches"],groups[1]["views"],groups[1][4]),(4,2,3))

    def test_gallery_advice_separates_drift_from_reference_issues(self):
        a,b = np.eye(2)
        self.assertEqual(gallery_advice([a]*5,[a],Policy()),"")
        alerts = gallery_advice([a]*4+[b],[a,b],Policy())
        self.assertIn("photos 5",alerts)
        self.assertIn("1/2",alerts)
