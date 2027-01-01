"""Anonymous framing measurements shared by the live preview and saved coverage."""
from collections import Counter

import cv2


LABELS = tuple(f"{row}{col}" for row in "ABC" for col in range(1, 5))
ADVICE = {
    "small": ("too small", "Frame fewer seats or raise the camera resolution."),
    "dark": ("low light", "Add light in front of the students."),
    "bright": ("too bright", "Reduce glare or lower the exposure."),
    "soft": ("low detail", "Check focus and motion blur."),
    "uncertain": ("unclear face", "Check the angle and obstructions."),
}


def region_index(box, width, height):
    x, y, right, bottom = box
    col = max(0, min(3, (2 * (x + right)) // width))
    row = max(0, min(2, (3 * (y + bottom)) // (2 * height)))
    return int(4 * row + col)


def assess(image, box, reliable, regions, *, minimum, focus_limit):
    """Return the existing recognition gate and focus score. Light is advisory only."""
    height, width = image.shape[:2]
    left, top, right, bottom = box
    cell = LABELS[region_index(box, width, height)]
    counts = regions.setdefault(cell, Counter())
    counts["seen"] += 1
    side = min(right-left, bottom-top)
    if side < minimum:
        counts["small"] += 1
        return False, 0.0
    if not reliable:
        counts["uncertain"] += 1
        return False, 0.0
    gray = cv2.cvtColor(image[top:bottom, left:right], cv2.COLOR_BGR2GRAY)
    light = cv2.mean(gray)[0]
    if light < 50:
        counts["dark"] += 1
    elif light > 210:
        counts["bright"] += 1
    laplacian = cv2.Laplacian(gray, cv2.CV_64F)
    focus = cv2.meanStdDev(laplacian)[1][0, 0] ** 2
    # Keep exact boundary behavior for both the matching gate and sample eligibility.
    if abs(focus-focus_limit) < 1e-7 or abs(focus-60) < 1e-7:
        focus = laplacian.var()
    if focus < focus_limit:
        counts["soft"] += 1
        return False, focus
    counts["usable"] += 1
    return True, focus


def issues(counts):
    return sorted((key for key in ADVICE if counts.get(key, 0)),
                  key=lambda key: -counts[key])


def describe(label, counts):
    if not counts:
        return f"{label}   No faces detected. Check the seats in the preview."
    reasons = issues(counts)
    line = f"{label}   {counts.get('usable', 0)}/{counts['seen']} usable"
    if reasons:
        details = ", ".join(f"{counts[key]} {ADVICE[key][0]}" for key in reasons)
        return f"{line}\n{details}\n{ADVICE[reasons[0]][1]}"
    return f"{line}\nNo framing warnings."


def comparison(label, current, previous):
    """Compare like regions without treating missing observations as improvements."""
    if previous is None:
        return ""
    before, now = previous.get(label), current.get(label)
    if not before:
        return "No earlier detections here." if now else ""
    if not now:
        return f"Previously {before['seen']} detected. Check the view again."
    good = before.get("usable", 0)
    changes = [f"{ADVICE[key][0]} {before.get(key,0)} → {now.get(key,0)}"
               for key in ADVICE if before.get(key,0) != now.get(key,0)]
    line = f"Previous check   {good}/{before['seen']} usable"
    if changes:
        line += "\n" + ", ".join(changes)
    if before["seen"] != now["seen"]:
        line += "\nDetection count changed."
    return line


def review_regions(current, previous):
    """Visit active warnings first, then regions with fewer detections."""
    active = [label for label in LABELS if issues(current.get(label, {}))]
    lost = [label for label in LABELS if label not in active
            and (previous or {}).get(label, {}).get("seen", 0) > current.get(label, {}).get("seen", 0)]
    return active + lost


def priority(regions):
    """Choose an occupied cell with the most rejected detections, then warnings."""
    def rank(label):
        counts = regions[label]
        return (counts["seen"] - counts.get("usable", 0),
                sum(counts.get(key, 0) for key in ADVICE), counts["seen"])
    return max((label for label in LABELS if label in regions), key=rank, default=None)


def warning_history(views):
    """Index only anonymous warnings, in capture order, for one camera."""
    history = {}
    for view in sorted(views, key=lambda item: item.get("position", 0)):
        for name, counts in (view.get("region_quality") or {}).items():
            if name in LABELS and issues(counts):
                history.setdefault(name, []).append((view.get("point"), view.get("time"), counts))
    return history


def recurring(views):
    """Independent checkpoints, not multiple frames at the same point."""
    points = {}
    for view in views:
        point = view.get("point")
        if not point:
            continue
        for label, counts in (view.get("region_quality") or {}).items():
            if label in LABELS and counts.get("seen", 0):
                points.setdefault(label, {}).setdefault(point, Counter()).update(counts)
    repeated = {}
    for label, samples in points.items():
        for key in ADVICE:
            affected = sum(2*counts[key] >= counts["seen"] for counts in samples.values())
            if affected >= 3 and affected*2 > len(samples):
                repeated.setdefault(label, {})[key] = (affected, len(samples))
    return repeated


def placement_tip(views):
    """Use only occupied regions and repeated measurements on the selected camera."""
    points = {}
    for view in views:
        point = view.get("point")
        if not point:
            continue
        for label, counts in (view.get("region_quality") or {}).items():
            if label in LABELS and counts.get("seen", 0):
                points.setdefault(label, {}).setdefault(point, Counter()).update(counts)
    hot = []
    for label, samples in points.items():
        affected = sum(2*(row["small"] + row["distant"]) >= row["seen"]
                       for row in samples.values())
        if affected >= 3 and affected*2 > len(samples):
            hot.append(LABELS.index(label))
    if not hot:
        return ""
    names = ", ".join(LABELS[i] for i in sorted(hot))
    sides = {i % 4 < 2 for i in hot}
    rows = {i // 4 for i in hot}
    if len(sides) == 1:
        area = "left" if True in sides else "right"
    elif len(rows) == 1:
        area = ("upper", "middle", "lower")[next(iter(rows))]
    else:
        return f"Small faces across {names}. Try higher resolution or split coverage between two cameras."
    return (f"Small faces at {names}. Try a closer view of the {area} seats in the image. "
            "Recheck the opposite edge before saving.")


def camera_recommendation(camera, repeated):
    """Choose a common adjustment across recurring regions on just this feed."""
    groups = {cause: [name for name in LABELS if cause in repeated.get(name, {})]
              for cause in ADVICE}
    prefix = f"Camera {camera}   ·   "
    if groups["dark"] and groups["bright"]:
        return (prefix + "Low light at " + ", ".join(groups["dark"]) +
                " and glare at " + ", ".join(groups["bright"]) +
                ". Balance lighting locally before changing camera exposure.")
    cause = max(groups, key=lambda key: (
        len(groups[key]), sum(repeated[name][key][0] for name in groups[key])))
    if not groups[cause]:
        return ""
    label, tip = ADVICE[cause]
    return f"{prefix}{label.capitalize()} at {', '.join(groups[cause])}. {tip}"


def summarize(views):
    """Aggregate only measured views. Legacy lectures lack cause counts."""
    result = {}
    for view in views:
        for label, counts in (view.get("region_quality") or {}).items():
            if label in LABELS:
                result.setdefault(label, Counter()).update(counts)
    return result


def mark_grid(image):
    """Draw camera-relative guides on the disposable preview copy."""
    height, width = image.shape[:2]
    if width < 160 or height < 100:
        return
    thickness = max(1, round(width / 640))
    for col in range(1, 4):
        x = round(width*col/4)
        cv2.line(image, (x, 0), (x, height-1), (180, 188, 180), thickness)
    for row in range(1, 3):
        y = round(height*row/3)
        cv2.line(image, (0, y), (width-1, y), (180, 188, 180), thickness)
    scale = min(width/950, height/470)
    for i, name in enumerate(LABELS):
        row, col = divmod(i, 4)
        origin = (round(width*(col+.04)/4), round(height*(row+.91)/3))
        for color, weight in (((22, 38, 34), 3), ((255, 255, 255), 1)):
            cv2.putText(image, name, origin, cv2.FONT_HERSHEY_SIMPLEX, scale,
                        color, weight*thickness, cv2.LINE_AA)
