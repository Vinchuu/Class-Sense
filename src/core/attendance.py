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

from core.capture_schedule import checkpoint_time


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
        if len(ranked) > 1 and (not isfinite(ranked[1][1]) or ranked[1][0] == name
                                or score - ranked[1][1] < self.margin):
            return name, score, "ambiguous"
        if score >= self.strong:
            return name, score, "strong"
        return name, score, "probable" if score >= self.match else "review"


def explain_attendance(status, count, *, strict=False, paired=False, guarded=False, solo=None):
    """Explain the proposal using the recorded rule and independent checkpoint count."""
    if status == "Not detected":
        return "No candidate recorded. This does not establish absence."
    if guarded and not strict:
        if not count:
            return "No unflagged match counted. Check the evidence."
        prefix = "Met" if status == "Present" else "Needs"
        single = f"one score ≥ {solo:.2f} or " if solo is not None and solo <= 1 else ""
        return f"{count} unflagged. {prefix} {single}two matches 60 s apart with valid times."
    if not count:
        return "No candidate passed the match checks. Review the photos."
    if strict or paired:
        rule = "a strong match and another" if strict else "two matches"
        prefix = "Confirmed by" if status == "Present" else "Still needs"
        return f"{count} counted. {prefix} {rule} at least 60 s apart."
    if status == "Review":
        return "One match. A second checkpoint or a strong match is needed."
    if count == 1:
        return "One strong match met the standard rule."
    return f"Matches at {count} distinct checkpoints met the standard rule."


def explain_decision(decision, flagged=False):
    """Describe recorded evidence without reapplying today's thresholds to older lectures."""
    reasons = {
        "review": "Similarity fell below the match threshold. Check the photo.",
        "ambiguous": "The top two candidates scored too closely to separate.",
        "weak support": "Enrollment photos disagree or too few support this match. Verify manually.",
        "camera conflict": "Another camera found a competing enrollment at this checkpoint. Check both views.",
        "roster conflict": "Another enrollment outside this roster also matched. Verify the photo.",
        "conflict": "Multiple faces suggested the same student in this photo.",
        "adaptive": "An approved recent sample supported a weaker original match.",
        "probable": "This match counted toward the checkpoint but fell below the strong threshold.",
        "strong": "The match reached the strong threshold.",
        "poor quality": "The face did not pass the image quality checks.",
        "unknown": "No candidate reached the review threshold.",
    }
    reason = reasons.get(decision, "Check the original photo.")
    return reason + (" Inspect the presentation flag manually." if flagged else "")


def calibration_curve(path):
    return threshold_trial(path)[0]


def reliability(calibration, evaluation):
    """Fit monotone bin rates on calibration pairs only, then score independent pairs."""
    def bucket(score):
        return min(9, max(0, int(score * 10)))

    bins = [[0, 0] for _ in range(10)]
    for label, values in calibration.items():
        for value in values:
            row = bins[bucket(value)]
            row[0] += int(label == "genuine")
            row[1] += 1
    # Pool adjacent bins whose observed genuine rates are out of order.
    blocks = []
    for i, (hits, total) in enumerate(bins):
        if not total:
            continue
        while blocks and blocks[-1][1] * total > hits * blocks[-1][2]:
            _, h, n = blocks.pop()
            hits, total = hits + h, total + n
        blocks.append((i, hits, total))
    rates = {i: hits / total for i, hits, total in blocks}
    lookup = [next((p for end, p in rates.items() if i <= end), rates[blocks[-1][0]])
              for i in range(10)]
    prior = sum(h for _, h, _ in blocks) / sum(n for _, _, n in blocks)
    error = baseline = count = 0
    for label, values in evaluation.items():
        for value in values:
            truth = int(label == "genuine")
            error += (lookup[bucket(value)] - truth)**2
            baseline += (prior - truth)**2
            count += 1
    return lookup, error / count, baseline / count, count


def _score_groups(path):
    groups = {split: {"genuine": [], "impostor": []} for split in ("calibration", "evaluation")}
    sources = {}

    with open(path, encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        split_file = "split" in (reader.fieldnames or ())
        for row in reader:
            label = row.get("label")
            if label not in groups["calibration"] or not row.get("score"):
                raise ValueError("Expected CSV columns label,score with genuine or impostor rows.")
            score = float(row["score"])
            if not -1 <= score <= 1:
                raise ValueError("Cosine scores must be between -1 and 1.")
            split = "calibration"
            if split_file:
                split = (row.get("split") or "").strip().lower()
                ids = [(row.get(k) or "").strip().casefold() for k in ("subject_a","subject_b")]
                if split not in groups or not all(ids):
                    raise ValueError("Use calibration or evaluation with subject_a and subject_b.")
                if (ids[0] == ids[1]) != (label == "genuine"):
                    raise ValueError("Subject IDs do not agree with the genuine or impostor label.")
                if any(sources.setdefault(key, split) != split for key in ids):
                    raise ValueError("Keep each subject in one split only.")
            groups[split][label].append(score)
    return groups, split_file


def conservative_trial(path, policy):
    """Minimize false accepts without increasing calibration misses or lowering Match."""
    groups, split = _score_groups(path)
    if not split:
        raise ValueError("Include independent calibration and evaluation identities.")
    def counts(group, cutoff):
        return (cutoff, sum(v >= cutoff for v in group["impostor"]), len(group["impostor"]),
                sum(v < cutoff for v in group["genuine"]), len(group["genuine"]))
    fit = groups["calibration"]
    start = counts(fit, policy.match)
    candidates = [r for r in _curve(fit) if policy.match < r[0] < policy.strong and r[3] <= start[3]]
    chosen = min([start, *candidates], key=lambda r: (r[1], r[0]))
    evaluation = groups["evaluation"]
    _curve(evaluation)
    return [counts(evaluation, row[0]) for row in (start, chosen)]


def threshold_trial(path, *, with_reliability=False):
    """Select on calibration identities and evaluate the fixed estimate on separate people."""
    groups, split_file = _score_groups(path)
    curve = _curve(groups["calibration"])
    if not split_file:
        return (curve, None, None) if with_reliability else (curve, None)
    estimate = best_cutoff(curve)
    held = next(row for row in _curve(groups["evaluation"]) if row[0] == estimate)
    if with_reliability:
        return curve, held, reliability(groups["calibration"], groups["evaluation"])
    return curve, held


def _curve(groups):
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


def cautious_cutoff(curve, review, strong):
    """Minimize observed false accepts, then misses, inside the permitted range."""
    valid = [row for row in curve if review < row[0] < strong]
    if not valid:
        raise ValueError("No tested threshold fits between Review and Strong.")
    return min(valid, key=lambda row: (row[1], row[3], -row[0]))[0]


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
    rival: str | None = field(default=None, repr=False)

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
    paired_timing: bool = False
    guarded_timing: bool = False
    roster_check: bool = False
    photo_consensus: bool = False
    draft_digest: bytes | None = field(default=None, repr=False, compare=False)

    def reconcile_cameras(self, captures):
        """Hold a lone camera vote contradicted by a semester match before saving."""
        if not (self.guarded_timing and self.roster_check and len(captures) > 1):
            return
        if len({c.checkpoint for c in captures}) != 1:
            return
        disputed, votes = {}, {}
        for view in captures:
            for face in view.detections:
                if not face.student or face.flagged:
                    continue
                if face.decision == "roster conflict" and face.score >= self.policy.match:
                    disputed.setdefault(face.student, set()).add(view.camera)
                elif face.decision in ("probable", "strong", "adaptive"):
                    votes.setdefault(face.student, set()).add(view.camera)
        for view in captures:
            for face in view.detections:
                key = face.student
                if (key in disputed and disputed[key] - {view.camera}
                        and votes.get(key) == {view.camera} and not face.flagged
                        and face.decision in ("probable", "strong", "adaptive")):
                    face.decision = "camera conflict"
                    face.sample = None
                    other = min(disputed[key] - {view.camera})
                    warning = f"Check camera {other} for a competing enrollment."
                    warnings = view.metrics.setdefault("warnings", [])
                    if warning not in warnings:
                        warnings.append(warning)

    def append_checkpoint(self, captures):
        """Keep all decisions, but bound temporary appearance samples per student."""
        best = {}
        for view in captures:
            for face in view.detections:
                if face.sample is None:
                    continue
                if not face.student or face.decision != "strong" or face.flagged:
                    face.sample = None
                    continue
                other = best.get(face.student)
                if other is not None:
                    if other.score >= face.score:
                        face.sample = None
                        continue
                    other.sample = None
                best[face.student] = face
        self.captures.extend(captures)
        for key, face in best.items():
            samples = self._samples.setdefault(key, [])
            samples.append(face)
            if len(samples) > 8:
                # Keep the first four checkpoints and a rolling four recent ones.
                samples.pop(4).sample = None

    def checkpoints(self):
        groups = {}
        for index, capture in enumerate(self.captures, 1):
            groups.setdefault(capture.checkpoint or index, []).append(capture)
        return groups

    def label(self, key):
        return self.labels.get(key, key.replace("_", " "))

    def __post_init__(self):
        self._samples = {}
        if not self.roster:
            raise ValueError("Select at least one student for this lecture.")
        if len(set(self.roster)) != len(self.roster):
            raise ValueError("The lecture roster contains duplicate students.")

    @property
    def solo_threshold(self):
        return round(self.policy.strong + .10, 12)

    def results(self, adaptive=True):
        return self.assess(adaptive)[0]

    def assess(self, adaptive=True):
        """Count distinct checkpoints, using only one timestamp per camera group."""
        accepted = {"strong", "probable"}
        if adaptive:
            accepted.add("adaptive")
        guarded = self.guarded_timing and not self.strict_timing
        timed = self.strict_timing or self.paired_timing or guarded
        solo = set()
        threshold = self.solo_threshold
        seen, strong, counts = set(), set(), Counter()
        times, anchors = {}, {}
        for group in self.checkpoints().values():
            elapsed = checkpoint_time(group) if timed else None
            # Compare integer nanoseconds so binary float noise at exactly 60 s
            # cannot leave an otherwise qualifying pair in Review.
            elapsed_ns = round(elapsed * 1_000_000_000) if elapsed is not None else None
            matched = set()
            for view in group:
                for face in view.detections:
                    key = face.student
                    if not key:
                        continue
                    seen.add(key)
                    if face.decision not in accepted or (guarded and face.flagged):
                        continue
                    matched.add(key)
                    if (guarded and elapsed_ns is not None and face.decision == "strong"
                            and threshold <= 1 and threshold <= face.score <= 1.000001):
                        solo.add(key)
                    if face.decision == "strong":
                        strong.add(key)
                        if elapsed_ns is not None:
                            anchors.setdefault(key, set()).add(elapsed_ns)
            if elapsed_ns is not None:
                for key in matched:
                    times.setdefault(key, set()).add(elapsed_ns)
            counts.update(matched)
        if timed:
            if not self.strict_timing:
                anchors = times
            gap_ns = 60 * 1_000_000_000
            confirmed = {k for k, anchor in anchors.items()
                         if max(times[k])-min(anchor) >= gap_ns or max(anchor)-min(times[k]) >= gap_ns}
            if guarded:
                confirmed.update(solo)
        else:
            confirmed = strong | {k for k, n in counts.items() if n >= 2}
        results = {key: "Present" if key in confirmed else "Review" if key in seen else "Not detected"
                   for key in self.roster}
        return results, counts

    def repeated_pairs(self):
        """Count unordered ambiguous pairs once per checkpoint, in memory only."""
        roster = set(self.roster)
        pairs = Counter()
        for views in self.checkpoints().values():
            pairs.update({tuple(sorted((d.student, d.rival)))
                          for view in views for d in view.detections
                          if d.decision == "ambiguous" and not d.flagged
                          and d.student in roster and d.rival in roster and d.student != d.rival})
        return {pair: n for pair, n in pairs.items() if n >= 2}

    def camera_overlap(self):
        """Store one anonymous summary per multi-camera checkpoint."""
        roster = set(self.roster)
        result = {}
        for point, group in self.checkpoints().items():
            cameras = {}
            for view in group:
                cameras.setdefault(view.camera, set()).update(
                    f.student for f in view.detections if f.student in roster
                    and not (self.guarded_timing and f.flagged) and f.decision in ("strong", "probable", "adaptive"))
            if len(cameras) < 2:
                continue
            hits = Counter(key for keys in cameras.values() for key in keys)
            result[point] = dict(unique=len(hits), shared=sum(n > 1 for n in hits.values()),
                                        redundant=sum(hits.values()) - len(hits))
        return result

    def counts(self, adaptive=True):
        if self.guarded_timing:
            return self.assess(adaptive)[1]
        accepted = ("strong", "probable", "adaptive") if adaptive else ("strong", "probable")
        counts = Counter()
        for captures in self.checkpoints().values():
            counts.update({face.student for capture in captures for face in capture.detections
                           if face.decision in accepted})
        return counts
