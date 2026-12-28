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


def verify_run(folder):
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
