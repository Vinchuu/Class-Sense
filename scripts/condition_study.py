"""Run the paired condition test in a disposable gallery."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import skimage

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from core.condition_study import study, summarize
from core.experiment_manifest import load_fixture
from face_recognition_module import FaceRecognitionModule


def run():
    photo = load_fixture(Path(skimage.__file__).parent / "data/astronaut.png")
    with TemporaryDirectory() as work:
        engine = FaceRecognitionModule(experiment_root=Path(work) / "trial")
        return summarize(list(study(engine, photo)))


if __name__ == "__main__":
    print(json.dumps(run()))
