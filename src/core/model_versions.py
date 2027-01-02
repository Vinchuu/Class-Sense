"""Opt-in advisory model selection. Bundled weights stay immutable."""
from hashlib import sha256
from io import BytesIO
import json
import logging
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZipFile
import numpy as np
from core.quality import Stability, WEIGHTS


def validate(raw, digest):
    if len(raw) > 262144 or sha256(raw).hexdigest() != digest:
        raise ValueError("Incorrect model checksum or size")
    with ZipFile(BytesIO(raw)) as archive:
        if sum(i.file_size for i in archive.infolist()) > 262144:
            raise ValueError("Oversized weights")
    model = Stability(BytesIO(raw))
    params = [model.mean, model.scale, *(v for layer in model.layers for v in layer)]
    shapes = [(9,), (9,), (9,16), (16,), (16,8), (8,), (8,1), (1,)]
    if any(v.shape != shape or not np.isfinite(v).all() for v, shape in zip(params, shapes)):
        raise ValueError("Invalid stability network")
    if np.any(model.scale <= 0):
        raise ValueError("Invalid feature scaling")
    return model


def atomic_write(path, contents):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(contents)
    Path(tmp.name).replace(path)


def state(root):
    path = root/"selection.json"
    result = json.loads(path.read_bytes()) if path.exists() else ["bundled", "bundled"]
    if not isinstance(result, list) or len(result) != 2 or not all(
            isinstance(k, str) and (k == "bundled" or
            (len(k) == 64 and all(c in "0123456789abcdef" for c in k))) for k in result):
        raise ValueError("Invalid version selection")
    return result


def load(root, key):
    if key == "bundled":
        return Stability()
    return validate((root/(key+".npz")).read_bytes(), key)


def selected(root):
    try:
        return load(root, state(root)[0])
    except Exception:
        logging.exception("Could not load selected stability model. Using bundled weights.")
        return Stability()


def switch(root, candidate=None, *, bundled=False):
    if bundled:
        atomic_write(root/"selection.json", b'["bundled", "bundled"]')
        return "bundled"
    current, previous = state(root)
    if candidate is None:
        load(root, previous)
        key = previous
    else:
        info = json.loads((candidate/"experiment.json").read_bytes())
        stats = info["stability"]
        if (info["installed"]["stability_sha256"] != sha256(WEIGHTS.read_bytes()).hexdigest()
                or not stats["beats_installed"] or stats["mae"] >= stats["installed_mae"]):
            raise ValueError("Candidate must improve on this bundled version")
        key = stats["candidate_sha256"]
        raw = (candidate/"stability.npz").read_bytes()
        validate(raw, key)
        atomic_write(root/(key+".npz"), raw)
    if key != current:
        atomic_write(root/"selection.json", json.dumps([key,current]).encode())
    return key
