"""Session-local review hints. Never assign an identity from a position."""
from collections import defaultdict

from core.image_trials import overlap


def candidates(view):
    for number, face in enumerate(view.detections, 1):
        if (face.student and not face.flagged and len(face.box) == 4
                and face.decision in ("strong", "probable", "adaptive")):
            yield number, face


def transitions(lecture):
    """Compare unique overlapping detections on adjacent submissions of one camera."""
    previous = {}
    notes = {}
    for point, group in sorted(lecture.checkpoints().items()):
        for view in group:
            resolution = view.metrics.get("resolution")
            old = previous.get(view.camera)
            current = list(candidates(view))
            previous[view.camera] = point, resolution, current
            if not old or old[0] != point-1 or not resolution or resolution != old[1]:
                continue
            # Index previous box centers so crowded frames need few IoU comparisons.
            bins = defaultdict(list)
            for n, face in old[2]:
                l, t, r, b = face.box
                bins[(l+r)//128, (t+b)//128].append((n, face))
            matches = defaultdict(list)
            reverse = defaultdict(list)
            for n, face in current:
                l, t, r, b = map(int, face.box)
                if not (0 < r-l <= 8192 and 0 < b-t <= 8192):
                    continue
                for x in range(l//64, r//64+1):
                    for y in range(t//64, b//64+1):
                        for prior, other in bins.get((x, y), ()):
                            if overlap(face.box, other.box) >= .60:
                                matches[n].append((prior, other))
                                reverse[prior].append(n)
            for n, face in current:
                if len(matches[n]) != 1:
                    continue
                prior, other = matches[n][0]
                if len(reverse[prior]) == 1 and face.student != other.student:
                    notes[point, view.camera, n] = (
                        f"Different match here at checkpoint {point-1}, face {prior}. Check for movement.")
    return notes

def region_changes(lecture):
    """Compare weak hits with the last three direct views from the same camera."""
    from collections import deque
    from core.regions import LABELS, region_index

    history = defaultdict(lambda: deque(maxlen=3))
    notes = {}
    for point, group in sorted(lecture.checkpoints().items()):
        for view in group:
            resolution = view.metrics.get("resolution")
            try:
                width, height = map(int, str(resolution).split(" x "))
            except ValueError:
                continue
            if min(width, height) <= 0:
                continue
            for number, face in candidates(view):
                key = view.camera, resolution, face.student
                prior = history[key]
                cell = region_index(face.box, width, height)
                if face.decision == "strong" and face.original_score is None:
                    if not prior or prior[-1][0] != point:
                        prior.append((point, cell))
                    continue
                if len(prior) < 3 or point-prior[0][0] > 5:
                    continue
                home = prior[0][1]
                if not all(i < point and zone == home for i, zone in prior):
                    continue
                if max(abs(cell//4-home//4), abs(cell%4-home%4)) >= 2:
                    notes[point, view.camera, number] = (
                        f"Region {LABELS[cell]} after three strong matches in {LABELS[home]}. Check the photo.")
    return notes


def review_priorities(lecture, results, counts):
    """Evidence questions for a teacher, never a second attendance rule."""
    reasons = defaultdict(list)
    for key, status in results.items():
        if status == "Present" and counts.get(key) == 1:
            reasons[key].append("Single checkpoint")
    for view in lecture.captures:
        for face in view.detections:
            key = face.student
            if results.get(key) != "Present":
                continue
            if face.flagged:
                reasons[key].append("Presentation warning")
            if face.decision in ("conflict", "roster conflict", "camera conflict", "ambiguous", "weak support"):
                reasons[key].append(face.decision.capitalize())
            if face.original_score is not None:
                reasons[key].append("Image retry")
            if face.decision == "adaptive":
                reasons[key].append("Adaptive match")
    return {key: tuple(dict.fromkeys(items)) for key, items in reasons.items()}
