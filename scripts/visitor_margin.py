"""Repeat the same synthetic visitors under two semester comparison rules."""
import os
os.environ["OPENBLAS_NUM_THREADS"] = "1"
from collections import Counter
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from core.database import FaceDatabase
from core.experiments import distinct_visitors


def run(quality):
    with TemporaryDirectory() as work:
        engine = SimpleNamespace(db=FaceDatabase(Path(work)/"empty.pkl"))
        groups = {}
        for seed in range(51101,51131):
            for guard in (False,True):
                for row in distinct_visitors(engine, seed, guard_margin=guard, outside_quality=quality):
                    key = row["gallery"],row["rule"]
                    groups.setdefault(key,Counter()).update({k:row[k] for k in
                        ("false_marks","true_marks","present_review","present_undetected")})
    return [dict(reference_weight=quality,gallery=g,rule=r,**values) for (g,r),values in groups.items()]


if __name__ == "__main__":
    print(json.dumps(run(.92)+run(.80),indent=2))
