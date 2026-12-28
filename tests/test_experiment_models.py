"""Model provenance and fault handling for offline experiment runs."""
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from core.experiment_output import (MODEL_FILES, OUTPUTS, check_models, model_snapshot,
                                    staged_run, verify_run)


class ExperimentModelTests(TestCase):
    def setUp(self):
        workspace = TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name)
        self.models = self.root / "models"
        self.gallery = self.models / "buffalo_l"
        self.gallery.mkdir(parents=True)
        self.weights = self.models / "quality/stability.npz"
        self.weights.parent.mkdir()
        for name in MODEL_FILES:
            (self.gallery / name).write_bytes(b"original")

    def test_replaced_weights_even_with_same_size(self):
        original = model_snapshot(self.models)
        check_models(original, self.models)
        for name in MODEL_FILES:
            path = self.gallery / name
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, name):
                path.write_bytes(b"modified")
                check_models(original, self.models)
            path.write_bytes(b"original")

    def test_missing_and_empty_files(self):
        path = self.gallery / MODEL_FILES[1]
        path.unlink()
        with self.assertRaisesRegex(ValueError, path.name):
            model_snapshot(self.models)
        path.touch()
        with self.assertRaisesRegex(ValueError, path.name):
            model_snapshot(self.models)

    def test_optional_stability_added_changed_and_removed(self):
        disabled = model_snapshot(self.models)
        self.weights.write_bytes(b"first")
        with self.assertRaisesRegex(ValueError, "stability.npz"):
            check_models(disabled, self.models)
        enabled = model_snapshot(self.models)
        self.weights.write_bytes(b"second")
        with self.assertRaisesRegex(ValueError, "stability.npz"):
            check_models(enabled, self.models)
        self.weights.unlink()
        with self.assertRaisesRegex(ValueError, "stability.npz"):
            check_models(enabled, self.models)

    def test_archive_check_independent_of_installed_models(self):
        with staged_run(self.root, model_snapshot(self.models)) as (out, final):
            for name in OUTPUTS:
                (out / name).write_text("result")
        self.assertTrue(verify_run(final, models=self.models))
        (self.gallery / MODEL_FILES[0]).write_bytes(b"replacement")
        self.assertTrue(verify_run(final))
        with self.assertRaisesRegex(ValueError, MODEL_FILES[0]):
            verify_run(final, models=self.models)

    def test_cli_reports_missing_and_corrupt_models_without_publishing(self):
        shutil.copytree(ROOT / "src", self.root / "src", ignore=shutil.ignore_patterns("__pycache__"))
        (self.root / "scripts").mkdir()
        shutil.copy(ROOT / "scripts/experiments.py", self.root / "scripts")
        command = [sys.executable, "-B", "scripts/experiments.py"]
        for missing in (True, False):
            path = self.gallery / MODEL_FILES[0]
            if missing:
                path.unlink()
            else:
                path.write_bytes(b"invalid model")
            with self.subTest(missing=missing):
                run = subprocess.run(command, cwd=self.root, capture_output=True, text=True, timeout=60)
                self.assertEqual(run.returncode, 2, run.stderr)
                self.assertIn(path.name, run.stderr)
                self.assertNotIn("Traceback", run.stderr)
                self.assertFalse((self.root / "experiments").exists())
                self.assertFalse((self.root / "data").exists())
