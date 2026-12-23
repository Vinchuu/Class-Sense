"""Lecture-level decisions. A missed detection is never evidence of absence."""
from __future__ import annotations

from datetime import date
from uuid import uuid4
from collections import Counter
from bisect import bisect_left
from dataclasses import dataclass, field
import csv
from math import isfinite
from typing import Callable


@dataclass(frozen=True)
class Policy:
    review: float = 0.35
    match: float = 0.50
    strong: float = 0.65
    margin: float = 0.05

    def __post_init__(self):
        if not (0 < self.review < self.match < self.strong <= 1 and 0 < self.margin <= 1):
            raise ValueError("Use 0 < review < match < strong ≤ 1 and a positive margin ≤ 1.")

    def decide(self, ranked):
        if not ranked:
            return None, 0.0, "unknown"
        name, score = ranked[0]
        if not isfinite(score) or score < self.review:
            return None, score, "unknown"
        if len(ranked) > 1 and score - ranked[1][1] < self.margin:
            return name, score, "ambiguous"
        if score >= self.strong:
            return name, score, "strong"
        return name, score, "probable" if score >= self.match else "review"


def explain_decision(decision, flagged=False):
    """Describe recorded evidence without reapplying today's thresholds to older lectures."""
    reasons = {
        "review": "Similarity fell below the match threshold. Check the photo.",
        "ambiguous": "The top two candidates scored too closely to separate.",
        "conflict": "Multiple faces suggested the same student in this photo.",
        "adaptive": "An approved recent sample supported a weaker original match.",
        "probable": "A probable match needs another checkpoint unless a strong match exists.",
        "strong": "The match reached the strong threshold.",
        "poor quality": "The face did not pass the image quality checks.",
        "unknown": "No candidate reached the review threshold.",
    }
    reason = reasons.get(decision, "Check the original photo.")
    return reason + (" Inspect the presentation flag manually." if flagged else "")


def calibration_curve(path):
    """Return cutoff, false matches, impostors, missed matches and genuine trials."""
    groups = {"genuine": [], "impostor": []}
    with open(path, encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            label = row.get("label")
            if label not in groups or not row.get("score"):
                raise ValueError("Expected CSV columns label,score with genuine or impostor rows.")
            score = float(row["score"])
            if not -1 <= score <= 1:
                raise ValueError("Cosine scores must be between -1 and 1.")
            groups[label].append(score)
    genuine, impostor = groups.values()
    if not genuine or not impostor:
        raise ValueError("Include both genuine and impostor scores.")
    genuine.sort()
    impostor.sort()
    return [(t, len(impostor)-bisect_left(impostor, t), len(impostor),
             bisect_left(genuine, t), len(genuine))
            for t in (i/100 for i in range(1, 100))]


def best_cutoff(curve):
    return min(curve, key=lambda row: (row[1]*row[4] + row[3]*row[2], -row[0]))[0]


def calibrate(path):
    return best_cutoff(calibration_curve(path))


@dataclass
class Detection:
    box: tuple
    student: str | None
    score: float
    decision: str
    sample: object = field(default=None, repr=False)
    spoof: float | None = None
    original_score: float | None = None
    stability: float | None = None

    @property
    def flagged(self):
        return self.spoof is not None and self.spoof >= .85


@dataclass
class Capture:
    time: str
    detections: list[Detection]
    image: bytes | None
    camera: int = 1
    checkpoint: int = 0
    metrics: dict = field(default_factory=dict)
    image_reader: Callable[[], bytes] | None = field(default=None, repr=False, compare=False)

    def image_bytes(self):
        if self.image is not None:
            return self.image
        if self.image_reader is None:
            raise ValueError("Photo unavailable.")
        try:
            return self.image_reader()
        except Exception as exc:
            raise ValueError("Could not read the saved photo.") from exc


@dataclass
class Lecture:
    subject: str
    roster: tuple
    policy: Policy
    start: str
    captures: list[Capture] = field(default_factory=list)

    labels: dict = field(default_factory=dict)
    day: str = field(default_factory=lambda: date.today().isoformat())

    balanced: bool = False
    zones: dict = field(default_factory=dict)
    missing: dict = field(default_factory=dict)

    draft_id: str = field(default_factory=lambda: uuid4().hex)
    recovered: bool = False
    live: bool = False
    retry_mirror: bool = False
    term: str = ""

    stopped_s: int | None = None
    strict_timing: bool = False
    retry_covered: bool = False

    def checkpoints(self):
        groups = {}
        for index, capture in enumerate(self.captures, 1):
            groups.setdefault(capture.checkpoint or index, []).append(capture)
        return groups

    def label(self, key):
        return self.labels.get(key, key.replace("_", " "))

    def __post_init__(self):
        if not self.roster:
            raise ValueError("Select at least one student for this lecture.")
        if len(set(self.roster)) != len(self.roster):
            raise ValueError("The lecture roster contains duplicate students.")

    def confirmed_over_time(self, adaptive):
        """A strong observation and another accepted point at least a minute apart."""
        accepted = {"strong", "probable"}
        if adaptive:
            accepted.add("adaptive")
        times, anchors = {}, {}
        for group in self.checkpoints().values():
            elapsed = group[0].metrics.get("elapsed_s")
            if not isinstance(elapsed, (int, float)) or not isfinite(elapsed) or elapsed < 0:
                continue
            for view in group:
                for face in view.detections:
                    if face.decision in accepted and face.student:
                        times.setdefault(face.student, set()).add(elapsed)
                        if face.decision == "strong":
                            anchors.setdefault(face.student, set()).add(elapsed)
        return {key for key, strong in anchors.items()
                if max(times[key])-min(strong) >= 60 or max(strong)-min(times[key]) >= 60}

    def results(self, adaptive=True):
        counts = self.counts(adaptive)
        faces = [face for capture in self.captures for face in capture.detections if face.student]
        strong = {face.student for face in faces if face.decision == "strong"}
        seen = {face.student for face in faces}
        confirmed = self.confirmed_over_time(adaptive) if self.strict_timing else (
            strong | {key for key, count in counts.items() if count >= 2})
        return {
            name: "Present" if name in confirmed
            else "Review" if name in seen else "Not detected"
            for name in self.roster
        }

    def counts(self, adaptive=True):
        accepted = ("strong", "probable", "adaptive") if adaptive else ("strong", "probable")
        counts = Counter()
        for captures in self.checkpoints().values():
            counts.update({face.student for capture in captures for face in capture.detections
                           if face.decision in accepted})
        return counts
