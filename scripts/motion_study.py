"""Compare reconstruction against the best individual frame with registration errors."""
import json
import cv2
import numpy as np
from reconstruction import (Path, skimage, TemporaryDirectory, load_fixture, FaceRecognitionModule,
                            norm_crop, embed_crops, unit)


def imperfect(crop, width, residual, noise, seed):
    rng = np.random.default_rng(seed)
    grid = cv2.resize(crop, (2*width, 2*width), interpolation=cv2.INTER_AREA)
    grid = cv2.GaussianBlur(grid, (3,3), .8)
    merged = np.empty_like(grid)
    for y in range(2):
        for x in range(2):
            shift = rng.normal(0, 2*residual, 2)
            transform = cv2.getRotationMatrix2D((width,width), rng.normal(0,residual*2), 1.)
            transform[:,2] += shift
            moved = cv2.warpAffine(grid, transform, grid.shape[:2], borderMode=cv2.BORDER_REFLECT)
            sample = moved[y::2,x::2].astype(float)
            sample = np.clip(sample+rng.normal(0,noise,sample.shape),0,255).astype(np.uint8)
            merged[y::2,x::2] = sample
            yield cv2.resize(sample, (112,112), interpolation=cv2.INTER_CUBIC)
    yield cv2.resize(merged, (112,112), interpolation=cv2.INTER_CUBIC)


def run():
    image = load_fixture(Path(skimage.__file__).parent/"data/astronaut.png")
    with TemporaryDirectory() as work:
        engine = FaceRecognitionModule(experiment_root=Path(work)/"trial")
        face = max(engine.app.get(image), key=lambda f:f.det_score)
        crop = norm_crop(image, face.kps)
        reference = unit(face.embedding)
        for width in (16,24):
            for residual, noise in ((0,5),(.25,5),(.75,10),(1.5,15)):
                gains = []
                for seed in range(5):
                    views = imperfect(crop,width,residual,noise,seed)
                    scores = [float(unit(v) @ reference) for v in
                              embed_crops(engine.app.models["recognition"], views)]
                    gains.append(scores[-1]-max(scores[:-1]))
                yield dict(width=width, residual_px=residual, noise=noise,
                           wins=sum(v>0 for v in gains), trials=len(gains),
                           mean_gain=round(float(np.mean(gains)),4))


if __name__ == "__main__":
    print(json.dumps(list(run()),indent=2))
