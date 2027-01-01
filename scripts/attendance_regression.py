"""Independent synthetic two-camera regression. Never opens a register or camera."""
import os
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from core.attendance import Capture, Detection, Lecture, Policy
from core.database import FaceDatabase
from core.experiments import metrics
from core.registry import unit

BASELINE = ROOT / "research/attendance-regression.json"


def replay(db, seed):
    rng = np.random.default_rng(seed)

    def noise():
        return unit(rng.standard_normal(512))

    def variant(v, weight):
        return unit(weight*v + np.sqrt(1-weight**2)*noise())

    roster = tuple(f"student{i}" for i in range(100))
    visitors = tuple(f"visitor{i}" for i in range(6))
    bases = {key: noise() for key in roster}
    for i, key in enumerate(visitors):
        bases[key] = variant(bases[roster[-1-i]], rng.uniform(.74, .95))
        bases[f"other{i}"] = variant(bases[roster[i]], rng.uniform(.74, .95))
    db.data = {k: [variant(v, .92 if k in roster else .80) for _ in range(5)]
               for k, v in bases.items()}
    current = {k: variant(v, rng.uniform(.68, .98)) for k, v in bases.items()}
    policy = Policy()
    trials = {name: Lecture("simulation", roster, policy, "", live=True,
                            guarded_timing=True, roster_check=True)
              for name in ("single_camera", "two_cameras", "reconciled")}
    for point in range(1, 7):
        views = []
        # Ten late arrivals and six persistent visitors. Identical probes across rules.
        people = roster[:70 if point < 5 else 80] + visitors
        for camera in (1, 2):
            probes = [variant(current[k], rng.uniform(.64, .96)) for k in people
                      if k in visitors or rng.random() < .72]
            faces = [Detection((), *policy.decide(rank)) for rank in db.candidates(probes, roster)]
            seen = Counter(f.student for f in faces if f.student)
            held = db.roster_conflicts(probes, faces, roster, bases, policy, guard_margin=True)
            for i, face in enumerate(faces):
                if seen[face.student] > 1:
                    face.decision = "conflict"
                elif i in held:
                    face.decision = "roster conflict"
            views.append(Capture("", faces, None, camera, point, {"elapsed_s": (point-1)*600}))
        trials["single_camera"].captures.append(views[0])
        trials["two_cameras"].captures.extend(views)
        checked = deepcopy(views)
        trials["reconciled"].reconcile_cameras(checked)
        trials["reconciled"].captures.extend(checked)
    for name, lecture in trials.items():
        yield name, Counter(("present" if k in roster[:80] else "absent", status)
                            for k, status in lecture.results().items())


def run():
    totals = {}
    with TemporaryDirectory() as folder:
        db = FaceDatabase(Path(folder) / "trial.pkl")
        for seed in range(62001, 62021):
            for name, counts in replay(db, seed):
                totals.setdefault(name, Counter()).update(counts)
    return {name: metrics(counts) for name, counts in totals.items()}


def regressions(current, reference):
    for mode, baseline in reference.items():
        row = current[mode]
        for field in ("false_marks", "present_undetected", "true_marks"):
            before, after = baseline[field], row[field]
            if (after < before if field == "true_marks" else after > before):
                yield f"{mode} {field}: {before} -> {after}"


if __name__ == "__main__":
    results = run()
    print(json.dumps(results, indent=2))
    failures = list(regressions(results, json.loads(BASELINE.read_bytes())))
    if failures:
        raise SystemExit("\n".join(failures))
