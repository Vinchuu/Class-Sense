"""Run Days 14–19 in a temporary gallery. No enrollment data or network required."""
import csv
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import skimage
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from core.experiment_manifest import load_fixture, ASTRONAUT_SHA256
from core.experiment_output import model_snapshot
from core.paired_report import report
from core.paired_trials import (split_manifest, check_split, sessions, session_scores,
                                image_replay, image_scores, stability_replay)
from face_recognition_module import FaceRecognitionModule


def run(parent):
    parent.mkdir(exist_ok=True,parents=True)
    with TemporaryDirectory(dir=parent) as staging:
        root = Path(staging)
        dest = root/"results"
        dest.mkdir()
        def write(name, values):
            rows = list(values)
            with (dest/(name+".csv")).open("w",encoding="utf8",newline="") as file:
                writer = csv.DictWriter(file,fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
            print(name, len(rows), flush=True)
            return rows
        engine = FaceRecognitionModule(experiment_root=root/"trial")
        photo = load_fixture(Path(skimage.__file__).parent/"data/astronaut.png")
        left, right = [], []
        for seeds, group in ((range(1301,1305),left),(range(1401,1405),right)):
            for seed in seeds:
                group.extend(split_manifest(seed,100))
        check_split(left,right)
        write("calibration_sources",left)
        write("evaluation_sources",right)
        for split, sources in (("calibration",left),("evaluation",right)):
            cases = write(split+"_cases",(row for seed in sorted({r["seed"] for r in sources})
                                          for row in sessions(engine,seed)))
            scores = write(split+"_scores",session_scores(cases))
        images = write("image_pairs",image_replay(engine,photo))
        modes = write("mode_scores",image_scores(images))
        stability = write("stability",stability_replay(engine,photo))
        page = report(modes,scores,stability)
        (dest/"report.html").write_bytes(page.encode("utf8"))
        metadata = dict(version=1,report_sha256=sha256(page.encode("utf8")).hexdigest(),scope="Synthetic sessions and one shared photograph. No independent real identities.",
                        truth="Present at any scheduled slot of the full lecture. Late arrivals start at slot four. Outages remove slots one and four.",
                        updates="Simulated day-one samples used on day two. Contaminated gallery rotates one in five.",
                        mirror="Added matches are checkpoint evidence. A single probable match remains Review.",
                        memory="Process peak is cumulative, not per-mode allocation.",
                        fixture=ASTRONAUT_SHA256, models=model_snapshot(ROOT/"models"),
                        csv={p.name:sha256(p.read_bytes()).hexdigest() for p in sorted(dest.glob("*.csv"))})
        (dest/"conditions.json").write_text(json.dumps(metadata,indent=2),encoding="utf8")
        output = parent/("paired-"+datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
        dest.rename(output)
        return output


if __name__ == "__main__":
    print(run(ROOT/"experiments"))
