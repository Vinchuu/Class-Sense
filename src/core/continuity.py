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
