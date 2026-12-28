"""Regression checks for CSV scoring and the offline experiment manifest."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))
from evaluate import COLUMNS, evaluate
from core.experiment_manifest import check_trials, load_fixture, manifest, SEEDS
from unittest.mock import patch


class EvaluationInputTests(TestCase):
    def score(self, rows, header=",".join(COLUMNS)):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "labels.csv"
            path.write_text(header + "\n" + rows, encoding="utf-8-sig")
            return evaluate(path)

    def test_blank_and_disguised_duplicates(self):
        for key in ("L, ", "  ,S", " L,S", "L,S "):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.score("L,S,Present,1,Present\n" + key + ",Present,1,Present")

    def test_duplicate_truth_columns(self):
        with self.assertRaises(ValueError):
            self.score("L,S,Present,1,Absent,Present", ",".join(COLUMNS + ["actual"]))

    def test_shifted_row(self):
        with self.assertRaises(ValueError):
            self.score("L,S,Present,1,Absent,Present")

    def test_distinct_sessions_and_optional_columns(self):
        counts = self.score("L,S,Present,1,Absent,ok\nM,S,Review,0,Present,ok",
                            ",".join(COLUMNS + ["notes"]))
        self.assertEqual(counts["absent", "Present"], 1)
        self.assertEqual(counts["present", "Review"], 1)


class ManifestTests(TestCase):
    def test_overlapping_seeds(self):
        self.assertEqual(manifest()["absent"], 20)
        with patch.dict(SEEDS, {"support_seeds": [401]}), self.assertRaises(ValueError):
            manifest()

    def test_unexpected_source(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "astronaut.png"
            path.write_bytes(b"wrong file")
            with self.assertRaisesRegex(ValueError, "Unexpected astronaut"):
                load_fixture(path)

    def test_replaced_trial_and_bad_denominators(self):
        cases = [(6, "Originals", "Standard", None)]
        rows = [dict(seed=seed, checkpoints=6, gallery="Originals", rule="Standard",
                     true_marks=78, present_review=2, present_undetected=0,
                     false_marks=1, absent_review=0, absent_undetected=19)
                for seed in (401, 402)]
        check_trials(rows, [401, 402], cases)
        for change in (dict(seed=401), dict(true_marks=77), dict(false_marks=0),
                       dict(absent_review=-1, false_marks=2), dict(checkpoints=1)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                check_trials([rows[0], dict(rows[1], **change)], [401, 402], cases)
