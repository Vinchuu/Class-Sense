"""Frame-level measurements and paired evaluation of the same observations."""
from collections import Counter
import csv
from core.regions import LABELS, region_index
import cv2
import numpy as np


def inspect_view(frame, detections, *, region_quality=None):
    height, width = frame.shape[:2]
    scale = min(1, 640 / width)
    small = cv2.resize(frame, (max(1, int(width*scale)), max(1, int(height*scale))),
                       interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    light = round(float(gray.mean()), 1)
    detail = round(float(cv2.Laplacian(gray, cv2.CV_32F).var()), 1)
    warnings = []
    if light < 50:
        warnings.append("Low light")
    elif light > 210:
        warnings.append("Bright")
    if detail < 25:
        warnings.append("Low detail")
    if region_quality is None:
        cells = [[0, 0] for _ in LABELS]
        for face in detections:
            cell = cells[region_index(face.box, width, height)]
            cell[0] += 1
            cell[1] += int(face.decision != "poor quality")
    else:
        cells = [[region_quality.get(label, {}).get(field, 0) for field in ("seen", "usable")]
                 for label in LABELS]
    if not detections:
        warnings.append("No faces")
    elif sum(c[1] for c in cells) < len(detections)/2:
        warnings.append("Check face size or focus")
    result = dict(resolution=f"{width} x {height}", light=light, detail=detail, cells=cells,
                warnings=warnings, flagged=sum(f.flagged for f in detections),
                checked=sum(f.spoof is not None for f in detections))
    if region_quality is not None:
        result["region_quality"] = region_quality
    return result


def coverage(views):
    totals = [[0, 0] for _ in range(12)]
    for view in views:
        for cell, (seen, usable) in zip(totals, view.get("cells", [])):
            cell[0] += seen
            cell[1] += usable
    return totals


def weak_regions(views):
    """One camera at a time. Only flag repeated failures where faces were detected."""
    counts = [dict() for _ in range(12)]
    for i, view in enumerate(views):
        point = view.get("point") or i+1
        for cell, (seen, usable) in enumerate(view.get("cells", [])[:12]):
            if seen:
                total = counts[cell].setdefault(point, [0, 0])
                total[0] += seen
                total[1] += usable
    weak = []
    for cell, points in enumerate(counts):
        poor = sum(good * 2 < seen for seen, good in points.values())
        if poor >= 3 and poor * 2 > len(points):
            weak.append((cell, poor, len(points)))
    return weak


def compare(rows, labels, *, include_counts=False, breakdown=False):
    """Rejoin independent labels by lecture and internal student key. Ignore any edited prediction columns."""
    truth = {}
    with open(labels, encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not {"session", "student", "actual"} <= set(reader.fieldnames or ()):
            raise ValueError("Use the exported template with session, student and actual.")
        for i, row in enumerate(reader, 2):
            key = row["session"], row["student"]
            value = (row["actual"] or "").strip().lower()
            if key in truth or value not in ("present", "absent"):
                raise ValueError(f"Check duplicate or missing Present / Absent label on line {i}.")
            truth[key] = value == "present"
    if not rows or set(truth) != {(r[0],r[1]) for r in rows}:
        raise ValueError("Use every student from this lecture exactly once.")
    results = []
    for index in (2,3):
        counts = Counter((truth[r[0], r[1]], r[index]) for r in rows)
        tp, fp = counts[True,"Present"], counts[False,"Present"]
        n = sum(truth.values())
        def rate(num, den):
            return f"{num/den:.1%}" if den else "N/A"
        result = (rate(tp, tp+fp), rate(tp,n), fp, n-tp,
                  counts[True,"Review"] + counts[False,"Review"])
        if breakdown:
            result += (tp, n, len(rows)-n-fp, counts[True,"Review"], counts[False,"Review"])
        elif include_counts:
            result += (tp, n)
        results.append(result)
    return results


def evaluation_csv(results):
    """Stable aggregate output. No names, identifiers, file paths or timestamps."""
    from io import StringIO
    output = StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(("version", "gallery", "students", "actual_present", "tp", "fp", "tn", "fn",
                     "review_present", "review_absent", "precision", "recall", "f1"))
    for gallery, row in zip(("originals", "adaptive"), results, strict=True):
        precision, recall, fp, fn, _, tp, present, tn, rp, ra = row
        denominator = 2*tp + fp + fn
        writer.writerow((1, gallery, present+tn+fp, present, tp, fp, tn, fn, rp, ra,
                         precision, recall, f"{2*tp/denominator:.1%}" if denominator else "N/A"))
    return output.getvalue()


def model_timings(views, *, benchmark=False):
    from math import isfinite
    groups = {}
    for view in views:
        if all(isinstance(view.get(k), (int, float)) and isfinite(view[k]) and view[k] >= 0
               for k in ("detect_ms", "embed_ms", "total_ms", "embedded")):
            groups.setdefault((view["camera"], view.get("mode", "Unknown")), []).append(view)
    for (camera, mode), group in sorted(groups.items()):
        medians = [round(float(np.median([v[k] for v in group])), 1)
                   for k in ("detect_ms", "embed_ms", "total_ms")]
        totals = sorted(v["total_ms"] for v in group)
        faces = sum(v["embedded"] for v in group)
        row = (camera, mode, len(group), faces, *medians, round(totals[-1], 1))
        if benchmark:
            # Nearest rank. Below 20 samples the 95th percentile is simply the maximum.
            p95 = round(totals[-1-len(totals)//20], 1) if len(totals) >= 20 else "—"
            elapsed = sum(totals)
            rate = round(1000 * faces / elapsed, 2) if elapsed else "—"
            row += (p95, rate)
        yield row


def drift_counts(roster, originals, recent, threshold):
    """Count current approved vectors with weak support from all permanent references."""
    checked = weak = 0
    for key in roster:
        if key in originals and key in recent and len(originals[key]):
            for vector in recent[key]:
                checked += 1
                peak = max(float(ref @ vector) for ref in originals[key])
                weak += int(not np.isfinite(peak) or peak < threshold)
    return checked, weak


def camera_advice(weak):
    if not weak:
        return "No recurring quality issue identified. Empty cells alone cannot confirm a blind spot."
    cells = [cell for cell, _, _ in weak]
    if all(i % 4 < 2 for i in cells):
        return "Repeated issues on the image left. Try centering those seats, then check both edges."
    if all(i % 4 >= 2 for i in cells):
        return "Repeated issues on the image right. Try centering those seats, then check both edges."
    if all(i < 4 for i in cells):
        return "Check the upper row. Try tilting up slightly and recheck the bottom row."
    if all(i >= 8 for i in cells):
        return "Check the lower row. Try tilting down slightly and recheck the top row."
    return "Quality drops across the frame. Check focus and lighting before moving the camera."


def resource_advice(views, light):
    if light:
        return "Light mode is active. Use Benchmark Light.cmd to check this PC."
    totals = Counter()
    intervals = {}
    for view in views:
        if view.get("total_ms") is not None and (view.get("interval_s") or 0) > 0:
            point = view["point"]
            totals[point] += view["total_ms"]
            intervals[point] = view["interval_s"] * 1000
    if not totals:
        return "Run Benchmark Light.cmd for an offline CPU test. No scheduled timing data here."
    slow = sum(ms >= intervals[point] / 2 for point, ms in totals.items())
    if slow >= 2:
        return "Processing used half the interval at multiple checkpoints. Try Fast mode or a longer interval."
    if slow:
        return "One checkpoint used at least half the interval. Check the next lecture before changing modes."
    return "Processing fits the schedule so far. Try ClassSense Light.cmd if other apps slow down."


def camera_profiles(views):
    """Sum compact statistics for measured views only, including zero-match views."""
    profiles = {}
    for view in views:
        bins = view.get("similarity_bins")
        if not isinstance(bins, list) or len(bins) != 5 or "counted_students" not in view:
            continue
        counts = profiles.setdefault(view["camera"], Counter())
        counts["views"] += 1
        counts["matches"] += view["counted_students"]
        counts.update(dict(enumerate(bins)))
    return profiles


def gallery_advice(refs, recent, policy):
    from core.quality import reference_check, supports_update, stable_updates
    if len(refs) != 5:
        return ""
    weak, _ = reference_check(refs, policy)
    warnings = []
    if weak:
        warnings.append("Check reference photos " + ", ".join(map(str, weak)))
    if recent:
        held = len(recent) - len(stable_updates(refs, recent, policy))
        if held:
            warnings.append(f"Drift: {held} updates excluded from matching")
        failed = sum(not supports_update(refs, vector, policy) for vector in recent)
        if failed:
            warnings.append(f"Review updates ({failed}/{len(recent)} lack majority support)")
    return " · ".join(warnings)
