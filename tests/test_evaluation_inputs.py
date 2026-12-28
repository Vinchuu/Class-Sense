"""Regression checks for CSV scoring and the offline experiment manifest."""
import csv
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))
from evaluate import COLUMNS, evaluate
from core.experiment_output import OUTPUTS, staged_run, verify_run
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

    def test_invalid_counts_and_unclosed_labels(self):
        for count in ("", "-1", "1.2", "many"):
            with self.subTest(count=count), self.assertRaises(ValueError):
                self.score(f"L,S,Present,{count},Present")
        with self.assertRaises(csv.Error):
            self.score('L,S,Present,1,"Present')

    def test_comparison_accepts_reordering_and_checks_all_rows(self):
        with TemporaryDirectory() as folder:
            original = Path(folder) / "original.csv"
            review = Path(folder) / "review.csv"
            header = ",".join(COLUMNS) + "\n"
            original.write_text(header + "L,A,Present,3,\nL,B,Review,1,\n", encoding="utf8")
            rows = "L,B,Review,1,Present\nL,A,Present,3,Absent"
            review.write_text(header + rows, encoding="utf8")
            self.assertEqual(evaluate(review, original)["absent", "Present"], 1)
            for bad in (rows.splitlines()[0], rows.replace("L,B", "M,B"),
                        rows.replace("Review", "Present"), rows.replace(",3,", ",2,"),
                        rows + "\nL,C,Review,1,Absent"):
                review.write_text(header + bad, encoding="utf8")
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    evaluate(review, original)
            with self.assertRaisesRegex(ValueError, "blank actual"):
                evaluate(review, review)

    def test_two_divisions_with_repeated_rolls(self):
        with TemporaryDirectory() as folder:
            original = Path(folder) / "export.csv"
            labeled = Path(folder) / "review.csv"
            with original.open("w", newline="", encoding="utf-8-sig") as output:
                writer = csv.writer(output)
                writer.writerow(COLUMNS)
                for division in ("A", "B"):
                    for roll in range(1, 201):
                        writer.writerow(["lecture,1", f"{division}:{roll:03}", "Present", 3, ""])
            with original.open(encoding="utf-8-sig", newline="") as source:
                header, *rows = csv.reader(source)
            with labeled.open("w", newline="", encoding="utf-8-sig") as output:
                writer = csv.writer(output)
                writer.writerow(header)
                for row in reversed(rows):
                    row[-1] = "Absent" if row[1] == "B:077" else "Present"
                    writer.writerow(row)
            counts = evaluate(labeled, original)
            self.assertEqual(counts["present", "Present"], 399)
            self.assertEqual(counts["absent", "Present"], 1)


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


class ExperimentStorageTests(TestCase):
    def test_import_and_offline_gallery_skip_classroom_config(self):
        code = """
import sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
sys.modules["config"] = None
from face_recognition_module import FaceRecognitionModule
root = Path.cwd() / "gallery"
with patch("face_recognition_module.LocalAnalysis"), patch("face_recognition_module.Stability"):
    engine = FaceRecognitionModule(experiment_root=root)
    assert engine.terms.root == root
    assert engine.db.db_path.parent == root
    assert Path(engine.database_path).parent == root
    assert not engine.db.data
    assert set(Path.cwd().iterdir()) == {root}
"""
        with TemporaryDirectory() as folder:
            result = subprocess.run([sys.executable, "-B", "-c", code, str(ROOT / "src")],
                                    cwd=folder, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_existing_gallery_refused_before_model_load(self):
        from face_recognition_module import FaceRecognitionModule
        with TemporaryDirectory() as folder, patch("face_recognition_module.LocalAnalysis") as model:
            marker = Path(folder) / "students.sqlite"
            marker.write_bytes(b"existing")
            with self.assertRaises(FileExistsError):
                FaceRecognitionModule(experiment_root=Path(folder))
            model.assert_not_called()
            self.assertEqual(marker.read_bytes(), b"existing")


class ExperimentOutputTests(TestCase):
    def test_interruption_and_partial_output(self):
        with TemporaryDirectory() as folder:
            for error in (KeyboardInterrupt, ValueError):
                with self.assertRaises(error):
                    with staged_run(folder, {}) as (out, final):
                        (out / "trials.csv").write_text("one row")
                        self.assertFalse(final.exists())
                        if error is KeyboardInterrupt:
                            raise KeyboardInterrupt
                self.assertEqual(list(Path(folder).iterdir()), [])

    def test_verify_cli_without_site_packages(self):
        with TemporaryDirectory() as folder:
            with staged_run(folder, {}) as (out, final):
                for name in OUTPUTS:
                    (out / name).write_text("result")
            command = [sys.executable, "-S", "-B", str(ROOT / "scripts/experiments.py"),
                       "--verify", str(final)]
            result = subprocess.run(command, capture_output=True, text=True, cwd=folder)
            self.assertEqual(result.returncode, 0, result.stderr)
            (final / "summary.csv").write_text("modified")
            result = subprocess.run(command, capture_output=True, text=True, cwd=folder)
            self.assertEqual(result.returncode, 2)
            self.assertIn("summary.csv", result.stderr)

    def test_verify_complete_changed_missing_and_legacy(self):
        with TemporaryDirectory() as folder:
            with staged_run(folder, {"version": 1}) as (out, final):
                for name in OUTPUTS:
                    (out / name).write_text("result")
            verify_run(final)
            report = final / "report.html"
            report.write_text("changed")
            with self.assertRaisesRegex(ValueError, "report.html"):
                verify_run(final)
            report.unlink()
            with self.assertRaisesRegex(ValueError, "report.html"):
                verify_run(final)
            (final / "conditions.json").write_text("{}")
            with self.assertRaisesRegex(ValueError, "checksum"):
                verify_run(final)

    def test_changed_settings_missing_digest_and_legacy_warning(self):
        with TemporaryDirectory() as folder:
            with staged_run(folder, {"roster": 100}) as (out, final):
                for name in OUTPUTS:
                    (out / name).write_text("result")
            path = final / "conditions.json"
            meta = json.loads(path.read_text())
            self.assertTrue(verify_run(final))
            path.write_text(json.dumps(dict(meta, roster=10)))
            with self.assertRaisesRegex(ValueError, "settings"):
                verify_run(final)
            del meta["settings_sha256"]
            path.write_text(json.dumps(meta))
            with self.assertRaisesRegex(ValueError, "Missing settings"):
                verify_run(final)
            del meta["checksum_version"]
            path.write_text(json.dumps(meta))
            self.assertFalse(verify_run(final))

    def test_unexpected_files_block_publication_and_verification(self):
        with TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ValueError, "Unexpected"):
                with staged_run(folder, {}) as (out, final):
                    for name in OUTPUTS:
                        (out / name).write_text("result")
                    (out / "unrelated.csv").write_text("extra")
            self.assertFalse(final.exists())
            with staged_run(folder, {}) as (out, final):
                for name in OUTPUTS:
                    (out / name).write_text("result")
            (final / "extra").mkdir()
            with self.assertRaisesRegex(ValueError, "Unexpected"):
                verify_run(final)
            self.assertTrue((final / "extra").exists())

    def test_duplicate_metadata_fields_rejected(self):
        with TemporaryDirectory() as folder:
            (Path(folder) / "conditions.json").write_text('{"roster":100,"roster":10}')
            with self.assertRaisesRegex(ValueError, "Duplicate"):
                verify_run(folder)
