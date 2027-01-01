"""Small neural head estimating ArcFace stability under image degradation."""
from pathlib import Path

import cv2
import numpy as np

WEIGHTS = Path(__file__).resolve().parents[2] / "models/quality/stability.npz"


def features(crop, raw):
    """Compute stability inputs using OpenCV reductions, without pixel-sized float64 copies."""
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    low = cv2.pyrDown(gray)
    mean, std = cv2.meanStdDev(gray)

    # Round off cancellation noise on uniform 8-bit crops.
    contrast = std[0, 0] if std[0, 0] >= 1e-5 else 0.0

    def log_variance(image):
        sigma = cv2.meanStdDev(image)[1][0, 0]
        return np.log1p(sigma*sigma)

    return np.array([np.linalg.norm(raw), mean[0, 0], contrast,
                     cv2.countNonZero(cv2.compare(gray,15,cv2.CMP_LT))/gray.size,
                     cv2.countNonZero(cv2.compare(gray,240,cv2.CMP_GT))/gray.size,
                     log_variance(cv2.Laplacian(gray,cv2.CV_32F)),
                     log_variance(cv2.Laplacian(low,cv2.CV_32F)),
                     log_variance(cv2.Sobel(gray,cv2.CV_32F,1,0)),
                     log_variance(cv2.Sobel(gray,cv2.CV_32F,0,1))],dtype=np.float32)


class Stability:
    def __init__(self, path=WEIGHTS):
        with np.load(path, allow_pickle=False) as params:
            self.mean, self.scale = params["mean"], params["scale"]
            self.layers = [(params[f"w{i}"], params[f"b{i}"]) for i in range(3)]
        self.predict(np.zeros((1,9)))

    def predict(self, inputs):
        x = np.clip((np.asarray(inputs) - self.mean)/self.scale, -5, 5)
        for w,b in self.layers[:-1]:
            x = np.maximum(0,x@w+b)
        w,b = self.layers[-1]
        values = (x@w+b).reshape(-1)
        if not np.isfinite(values).all():
            raise ValueError("Invalid stability model output")
        return np.clip(values,0,1)


def second_view(policy, initial, mirror, pooled):
    """Only strengthen an existing, separated review candidate. Never create a strong match."""
    name, score, decision = policy.decide(initial)
    if decision != "review":
        return None
    for ranked in (mirror, pooled):
        candidate, _, status = policy.decide(ranked)
        if candidate != name or status not in ("probable", "strong"):
            return None
    return float(pooled[0][1])


def upper_face_detail(aligned, focus_limit):
    """Require detail on both sides of the eye band before a masked retry."""
    h, w = aligned.shape[:2]
    band = aligned[round(.32*h):round(.58*h), round(.18*w):round(.82*w)]
    if min(band.shape[:2]) < 4:
        return False
    gray = cv2.cvtColor(band, cv2.COLOR_BGR2GRAY)
    # Split first so a sharp edge down the middle cannot qualify both sides.
    return all(cv2.Laplacian(side, cv2.CV_32F).var() >= focus_limit
               for side in np.array_split(gray, 2, axis=1))


def recovery_views(crop, side, focus_limit):
    """Two derived views of one eligible crop. Leave the evidence image untouched."""
    if side < 28:
        return None
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    light = cv2.mean(gray)[0]
    if light < 25 or light > 200 or (side >= 64 and light >= 75):
        return None
    if not upper_face_detail(crop, focus_limit):
        return None
    if light < 75:
        lut = np.rint(255 * (np.arange(256) / 255) ** .65).astype(np.uint8)
        enhanced = cv2.LUT(crop, lut)
    else:
        enhanced = cv2.addWeighted(crop, 1.4, cv2.GaussianBlur(crop, (0, 0), 1), -.4, 0)
    return enhanced, cv2.flip(enhanced, 1)


def recovery_candidates(lecture, valid, aligned, focus_limit):
    """Only retry a near miss after a direct vote at an earlier checkpoint."""
    if not (lecture.live and lecture.guarded_timing and lecture.balanced and lecture.retry_mirror):
        return []
    floor = max(lecture.policy.review, lecture.policy.match - min(.05, lecture.policy.margin))
    indices = [i for i, (_, face, _) in enumerate(valid)
               if face.decision == "review" and face.score >= floor]
    if not indices:
        return []
    direct = {f.student for view in lecture.captures for f in view.detections
              if f.decision in ("strong", "probable") and not f.flagged and f.original_score is None}
    pending = lecture.results()
    result = []
    for i in sorted(indices, key=lambda i: -valid[i][1].score):
        face = valid[i][1]
        if face.student not in direct or pending.get(face.student) != "Review":
            continue
        x, y, right, bottom = face.box
        pair = recovery_views(aligned[i], min(right-x, bottom-y), focus_limit)
        if pair is not None:
            result.append((i, pair))
            if len(result) == 8:
                break
    return result


def upper_face_views(aligned):
    """Suppress lower-face texture after alignment without modifying the source image."""
    masked = aligned.copy()
    masked[round(len(masked)*.60):] = 127
    return masked, cv2.flip(masked, 1)


def reference_check(references, policy):
    """Flag photos that agree with fewer than half of the other enrollment views."""
    vectors = np.asarray(references, dtype=np.float32)
    if len(vectors) < 3:
        return (), policy.match
    scores = vectors @ vectors.T
    np.fill_diagonal(scores, -np.inf)
    support = (scores >= policy.match).sum(axis=1)
    weak = tuple(int(i)+1 for i in np.flatnonzero(2*support < len(vectors)-1))
    # An experimental safeguard, never a relaxation of the administrator's cutoff.
    cutoff = min(policy.strong, policy.match + policy.margin * min(2, len(weak)))
    return weak, cutoff


def enrollment_summary(vectors, ratings, policy):
    """Keep image quality separate from agreement between references."""
    if len(vectors) != 5 or len(ratings) != 5:
        raise ValueError("Complete all five reference slots first.")
    weak, _ = reference_check(vectors, policy)
    scores = [score for score, _ in ratings]
    lowest = scores.index(min(scores)) + 1
    advice = ("Check identity in photo " + ", ".join(map(str, weak)) if weak
              else f"Lowest quality in photo {lowest} ({min(scores)}/100)")
    return f"Average quality {sum(scores)/5:.0f}/100   ·   {advice}"


def stable_updates(references, recent, policy):
    """Exclude runs of three or more weak updates without editing stored vectors."""
    n = len(recent)
    if n < 6 or len(references) != 5:
        return recent
    scores = np.asarray(recent) @ np.asarray(references).T
    support = np.sort(scores, axis=1)[:, -3:].mean(axis=1)
    # Compare with the original enrollment, never with another adaptation.
    boundary = min(policy.strong + .05, float(np.median(support[:3])) - .10)
    kept = list(recent[:3])
    start = 3
    for i in range(3, n+1):
        if i < n and support[i] < boundary:
            continue
        if i - start < 3:
            kept.extend(recent[start:i])
        if i < n:
            kept.append(recent[i])
        start = i+1
    return kept


def supports_update(references, vector, policy):
    """Reject a new sample unless a majority of permanent views support it."""
    if len(references) < 3:
        return False
    scores = np.asarray(references) @ vector
    return int(np.count_nonzero(scores >= policy.match)) > len(references)//2


def check_support(lecture, detections, probes, originals):
    """Only demote. A borderline adaptive match must still have original evidence."""
    held = 0
    for face, probe in zip(detections, probes, strict=True):
        if face.decision not in ("strong", "probable", "adaptive"):
            continue
        refs = originals.get(face.student, ())
        if len(refs) < 3:
            continue
        weak, cutoff = reference_check(refs, lecture.policy)
        policy = lecture.policy
        norm = np.linalg.norm(probe)
        scores = np.asarray(refs) @ (probe / max(norm, 1e-12))
        floor = policy.review if face.decision == "adaptive" else policy.match
        # An original score is required even after a masked or mirrored retry.
        supported = np.count_nonzero(scores >= floor) >= 2
        # Recover only direct matches with three consistent views near the cutoff.
        if not supported and not weak and face.original_score is None and face.decision == "probable":
            lower = max(policy.review, policy.match - min(.05, policy.margin))
            third = np.partition(scores, -3)[-3]
            supported = third >= lower and scores.max() - third <= .10
        if not supported or (weak and face.score < cutoff):
            face.decision = "weak support"
            face.sample = None
            held += 1
    return held
