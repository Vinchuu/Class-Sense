"""Run offline comparisons and publish only complete aggregate results."""
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import attendance_regression as attendance
import reconstruction
from core.experiment_manifest import ASTRONAUT_SHA256
from core.experiment_output import model_snapshot
from core.study_report import render


def run(parent):
    parent.mkdir(exist_ok=True, parents=True)
    baseline = attendance.BASELINE.read_bytes()
    camera = attendance.run()
    failures = list(attendance.regressions(camera, json.loads(baseline)))
    from core.condition_study import study, summarize
    from core.experiment_manifest import load_fixture
    import skimage
    image = load_fixture(Path(skimage.__file__).parent/"data/astronaut.png")
    with TemporaryDirectory() as work:
        engine = reconstruction.FaceRecognitionModule(experiment_root=Path(work)/"trial")
        images = summarize(list(study(engine, image)))
        paired = list(reconstruction.evaluate(engine, image))
    with TemporaryDirectory(dir=parent) as folder:
        dest = Path(folder) / "study"
        dest.mkdir()
        (dest / "report.html").write_text(render(camera, images, failures, paired), encoding="utf8")
        results = dict(reconstruction=paired, cameras=camera, conditions=images, regressions=failures)
        (dest / "results.json").write_text(json.dumps(results, indent=2), encoding="utf8")
        manifest = dict(seeds=[62001, 62020], fixture=ASTRONAUT_SHA256,
                        baseline=sha256(baseline).hexdigest(), models=model_snapshot(ROOT / "models"),
                        files={p.name: sha256(p.read_bytes()).hexdigest() for p in dest.iterdir()})
        (dest / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf8")
        output = parent / ("camera-study-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
        dest.rename(output)
    return output, failures


if __name__ == "__main__":
    output, failures = run(ROOT / "experiments")
    print(output / "report.html")
    if failures:
        raise SystemExit("\n".join(failures))
