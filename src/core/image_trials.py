"""Single-source face size experiment. No register access or retained frames."""
from collections import Counter
from itertools import product
from hashlib import sha256
from math import isfinite

import cv2
import numpy as np

WIDTHS = (8, 12, 16, 24, 40, 64, 88)
TRANSFORMS = {
    "Clear": (0.0, 1.0),
    "Blur": (1.5, 1.0),
    "Dim": (0.0, 0.35),
    "Bright": (0.0, 1.6),
}
MODES = ("Fast", "Balanced")
MIN_OVERLAP = 0.3


def settings():
    return dict(target_widths_px=WIDTHS, modes=MODES, min_iou=MIN_OVERLAP,
                resize="INTER_AREA, fixed face center, 512x512 canvas, BGR padding 127",
                zone_percent=[15, 0, 65, 65],
                transforms={key: dict(sigma_px=sigma, gain=gain)
                            for key, (sigma, gain) in TRANSFORMS.items()})


def views(photo, box):
    """Scale the full photograph first. Preserve the reference box center to within a pixel."""
    x1, y1, x2, y2 = map(int, box)
    h, w = photo.shape[:2]
    if not (0 <= x1 < x2 <= w and 0 <= y1 < y2 <= h):
        raise ValueError("Invalid reference face bounds.")
    for target in WIDTHS:
        ratio = target / (x2 - x1)
        nw, nh = max(1, round(w*ratio)), max(1, round(h*ratio))
        dx = round((x1+x2)/2 * (1-nw/w))
        dy = round((y1+y2)/2 * (1-nh/h))
        # Resize directly into a bounded canvas for the known fixture.
        if nw > 2*w or nh > 2*h:
            raise ValueError("Reference face too small for the planned scale range.")
        resized = cv2.resize(photo, (nw, nh), interpolation=cv2.INTER_AREA)
        canvas = np.full_like(photo, 127)
        left, top, right, bottom = max(0,dx), max(0,dy), min(w,dx+nw), min(h,dy+nh)
        canvas[top:bottom, left:right] = resized[top-dy:bottom-dy, left-dx:right-dx]
        projected = (x1*nw/w + dx, y1*nh/h + dy, x2*nw/w + dx, y2*nh/h + dy)
        for label, (sigma, gain) in TRANSFORMS.items():
            frame = cv2.convertScaleAbs(canvas, alpha=gain)
            if sigma:
                frame = cv2.GaussianBlur(frame, (0, 0), sigma)
            yield target, label, projected, frame


def overlap(a, b):
    area = lambda box: max(0, box[2]-box[0]) * max(0, box[3]-box[1])
    intersection = area((max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])))
    return intersection / (area(a) + area(b) - intersection) if intersection else 0.0


def measure(view, target, label, projected, frame):
    """Keep frame counts separate from the detection overlapping the expected face."""
    sigma, gain = TRANSFORMS[label]
    best = max(view.detections, key=lambda d: overlap(projected, d.box), default=None)
    iou = overlap(projected, best.box) if best else 0.0
    found = iou >= MIN_OVERLAP
    embedded = found and best.decision != "poor quality"
    return dict(frame_sha256=sha256(frame).hexdigest(), target_px=target, projected_px=round(projected[2]-projected[0], 2),
                transform=label, sigma_px=sigma, gain=gain,
                detected_px=best.box[2]-best.box[0] if found else None,
                iou=round(iou, 5), target_detected=int(found), target_embedded=int(embedded),
                outcome=best.decision if found else "not found")


def validate(rows):
    expected = Counter(product(WIDTHS, TRANSFORMS, MODES))
    if Counter((r["target_px"], r["transform"], r["mode"]) for r in rows) != expected:
        raise ValueError("Missing, unexpected or duplicate face size comparison.")
    matched = {}
    for row in rows:
        key = row["target_px"], row["transform"]
        signature = row["frame_sha256"], row["projected_px"]
        if matched.setdefault(key, signature) != signature:
            raise ValueError("Fast and Balanced must use the same image.")
        d, e = row["target_detected"], row["target_embedded"]
        if not (d in (0, 1) and e in (0, 1) and e <= d and d <= row["detections"] and e <= row["usable"] <= row["detections"]
                and bool(d) == bool(row["detected_px"])
                and (row["outcome"] != "not found") == bool(d)
                and (row["outcome"] not in ("poor quality", "not found")) == bool(e)
                and abs(row["projected_px"]-row["target_px"]) <= 0.5
                and (row["sigma_px"], row["gain"]) == TRANSFORMS[row["transform"]]
                and isfinite(row["processing_ms"]) and row["processing_ms"] >= 0):
            raise ValueError("Inconsistent face size measurements.")


def speed_comparison(rows):
    """Compare measured times only for complete trials on identical pixels."""
    from statistics import median
    grouped = {}
    for row in rows:
        if not row.get("target_px"):
            continue
        key = row["target_px"], row["transform"]
        group = grouped.setdefault(key, {})
        mode = row["mode"]
        if mode in group or mode not in MODES:
            return None
        group[mode] = row
    pairs = []
    for group in grouped.values():
        if len(group) != 2:
            return None
        a, b = (group[mode] for mode in MODES)
        if not a.get("frame_sha256") or a["frame_sha256"] != b.get("frame_sha256"):
            return None
        try:
            times = float(a["processing_ms"]), float(b["processing_ms"])
        except (KeyError, TypeError, ValueError):
            return None
        if not all(isfinite(t) and t > 0 for t in times):
            return None
        pairs.append(times)
    if pairs:
        return (len(pairs), median(a for a,b in pairs), median(b for a,b in pairs),
                median(b-a for a,b in pairs))
