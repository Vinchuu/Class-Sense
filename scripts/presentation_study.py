"""Offline presentation sensitivity probes using one fixture and a fixed box."""
import json
from pathlib import Path
import sys
import cv2
import numpy as np
import skimage

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"src"))
from core.attendance import Detection
from core.experiment_manifest import load_fixture
from core.presentation import PresentationCheck
from core.frame_history import FrameHistory


def probes(image):
    yield "Reference", image
    yield "Low contrast print", cv2.convertScaleAbs(image, alpha=.72, beta=36)
    y, x = np.indices(image.shape[:2])
    glare = 108*np.exp(-((x+.4*y-270)/32)**2)
    yield "Screen reflection", np.clip(image + glare[:, :, None], 0, 255).astype(np.uint8)
    yield "Blur", cv2.GaussianBlur(image, (9, 9), 2)
    yield "Exact replay", image.copy()


def run():
    source = load_fixture(Path(skimage.__file__).parent/"data/astronaut.png")
    checker = PresentationCheck()
    history = FrameHistory()
    for i, (label, image) in enumerate(probes(source), 1):
        key, prior = history.inspect(1, image, i)
        if prior is not None:
            yield dict(condition=label, status="Duplicate frame", flagged=None)
            continue
        history.recorded(key)
        face = Detection((179, 62, 271, 175), "fixture", .8, "strong")
        status = checker.check(image, [face])
        if status != "Checked":
            raise RuntimeError("Presentation model unavailable for study")
        yield dict(condition=label, status=status, flagged=face.flagged)


if __name__ == "__main__":
    print(json.dumps(list(run()), indent=2))
