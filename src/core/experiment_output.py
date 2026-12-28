"""Publish complete offline runs and detect missing or changed result files."""
from contextlib import contextmanager
from datetime import datetime
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

OUTPUTS = ("trials.csv", "summary.csv", "images.csv", "validation_trials.csv",
           "validation.csv", "support.csv", "support_trials.csv", "visitors.csv",
           "visitor_trials.csv", "report.html")


def fingerprints(folder):
    values = {}
    for name in OUTPUTS:
        path = folder / name
        if path.is_symlink() or not path.is_file() or not path.stat().st_size:
            raise ValueError(f"Missing or invalid experiment output {name}.")
        with path.open("rb") as stream:
            values[name] = hashlib.file_digest(stream, "sha256").hexdigest()
    return values


def _settings_digest(snapshot):
    encoded = json.dumps(snapshot, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(encoded.encode("utf8")).hexdigest()


def _unique_fields(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate field in conditions.json.")
    return obj


MODEL_FILES = ("det_10g.onnx", "w600k_r50.onnx")


def model_snapshot(models):
    """Read only the known local model paths, never filenames supplied by a report."""
    def digest(path):
        if not path.is_file() or not path.stat().st_size:
            raise ValueError(f"Missing or empty model {path.name}. Restore it in {path.parent}.")
        with path.open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest()

    models = Path(models)
    required = {name: digest(models / "buffalo_l" / name) for name in MODEL_FILES}
    weights = models / "quality" / "stability.npz"
    snapshot = dict(model_sha256=required, stability_enabled=weights.exists())
    if snapshot["stability_enabled"]:
        snapshot["stability_sha256"] = digest(weights)
    return snapshot


def check_models(expected, models):
    actual = model_snapshot(models)
    hashes = expected.get("model_sha256")
    if not isinstance(hashes, dict) or set(hashes) != set(MODEL_FILES):
        raise ValueError("Incomplete model checksums in the run settings.")
    for name in MODEL_FILES:
        if actual["model_sha256"][name] != hashes[name]:
            raise ValueError(f"Model differs from the recorded run settings. Check {name}.")
    if (expected.get("stability_enabled") is not actual["stability_enabled"]
            or expected.get("stability_sha256") != actual.get("stability_sha256")):
        raise ValueError("Stability model differs from the recorded run settings. Check stability.npz.")


def verify_run(folder, *, models=None):
    """Return False for legacy runs whose output checksums exclude the settings."""
    folder = Path(folder)
    path = folder / "conditions.json"
    if path.is_symlink() or not path.is_file():
        raise ValueError("Missing or invalid conditions.json.")
    if any(p.name not in (*OUTPUTS, "conditions.json") for p in folder.iterdir()):
        raise ValueError("Unexpected files or folders in the run. Keep unrelated copies separate.")
    metadata = json.loads(path.read_text(encoding="utf8"), object_pairs_hook=_unique_fields)
    expected = metadata.get("output_sha256") if isinstance(metadata, dict) else None
    if not isinstance(expected, dict) or set(expected) != set(OUTPUTS):
        raise ValueError("No complete output checksum list in conditions.json.")
    checked = "settings_sha256" in metadata
    if checked:
        digest = metadata.pop("settings_sha256")
        if digest != _settings_digest(metadata):
            raise ValueError("Run settings or output checksums changed in conditions.json.")
    elif "checksum_version" in metadata:
        raise ValueError("Missing settings checksum in conditions.json.")
    for name, value in fingerprints(folder).items():
        if expected[name] != value:
            raise ValueError(f"Experiment output changed since creation. Check {name}.")
    if models is not None:
        if not checked:
            raise ValueError("Cannot compare models without a settings checksum.")
        check_models(metadata, models)
    return checked


@contextmanager
def staged_run(parent, metadata):
    """Rename within one filesystem only after every output has been closed."""
    parent = Path(parent)
    parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=parent, prefix=".pending-") as temp:
        pending = Path(temp) / "results"
        pending.mkdir()
        final = parent / datetime.now().strftime("trial-%Y%m%d-%H%M%S-%f")
        yield pending, final
        snapshot = dict(metadata, output_sha256=fingerprints(pending), checksum_version=1)
        snapshot["settings_sha256"] = _settings_digest(snapshot)
        (pending / "conditions.json").write_text(
            json.dumps(snapshot, indent=2, allow_nan=False), encoding="utf8")
        verify_run(pending)
        pending.rename(final)
