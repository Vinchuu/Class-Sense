"""Lecture checkpoints on a fixed monotonic timeline, in seconds."""
from dataclasses import dataclass


@dataclass
class CaptureSchedule:
    start: float
    duration: int
    interval: int
    followups: bool = False
    extra_due: float | None = None

    recovery_cameras: tuple = ()
    confirm_late: bool = False

    def plan_followup(self, views, results, counts, missing=()):
        """Offer one last opportunity for a first counted match at the final slot."""
        if not self.followups or not views or views[0].metrics.get("scheduled_s") is None:
            return
        self.clear_extra()
        stamp = checkpoint_time(views)
        if stamp is None:
            return
        due = self.start + stamp + 75
        if due >= self.end or (self.due < self.end and due + 60 > self.due):
            return
        self.recovery_cameras = tuple(missing)
        self.confirm_late = self.due == self.end and any(
            results.get(f.student) == "Review" and counts.get(f.student) == 1
            and f.decision in ("probable", "strong", "adaptive") and not f.flagged
            for view in views for f in view.detections)
        if self.recovery_cameras or self.confirm_late:
            self.extra_due = due

    def clear_extra(self):
        self.extra_due = None
        self.recovery_cameras = ()
        self.confirm_late = False

    def extra_attempt(self, now, frames):
        if self.extra_due is None or now < self.extra_due:
            return None
        if now >= self.due or (self.due < self.end and now+60 > self.due):
            self.clear_extra()
            return None
        if not self.confirm_late:
            frames = {i: frames[i] for i in self.recovery_cameras if i in frames}
        if not frames:
            return None
        reason = "Final confirmation" if self.confirm_late else "Camera recovery"
        self.clear_extra()
        return frames, dict(self.record_attempt(now), followup=reason)

    def __post_init__(self):
        if self.interval <= 0 or self.duration <= 0:
            raise ValueError("Duration and interval must be positive.")
        self.due = self.start

    @property
    def end(self):
        return self.start + self.duration

    def submitted(self, now):
        """Consume a due slot once. Skip elapsed slots after a long outage."""
        if now < self.due or now >= self.end:
            return False
        slot = int((now-self.start) // self.interval)
        self.due = min(self.end, self.start + (slot+1)*self.interval)
        return True

    def record_attempt(self, now, manual=False):
        """Persist relative timing only. A manual capture can satisfy a due slot."""
        if not self.start <= now < self.end:
            raise ValueError("Capture outside the lecture.")
        if manual or now >= self.due:
            self.clear_extra()
        # Keep the fractional part for minimum-separation attendance rules.
        elapsed = now - self.start
        due = self.submitted(now)
        return dict(elapsed_s=elapsed, interval_s=self.interval, duration_s=self.duration,
                    scheduled_s=int(elapsed // self.interval) * self.interval if due else None,
                    manual=manual)

    def retry(self, now):
        # Never postpone the next regular slot for a failed attempt.
        self.due = min(self.due, now+10)


def schedule_minutes(duration, interval):
    """One validation path for both the editable preview and saved settings."""
    try:
        duration, interval = int(duration), int(interval)
    except ValueError:
        raise ValueError("Enter whole minutes in both fields.") from None
    if not 1 <= duration <= 1440:
        raise ValueError("Choose a lecture length from 1 to 1,440 minutes.")
    if not 1 <= interval <= duration:
        raise ValueError(f"Choose a capture interval from 1 to {duration} min.")
    return range(0, duration, interval)


def describe_schedule(slots):
    if len(slots) == 1:
        return "1 capture at the start of the lecture"
    if len(slots) > 6:
        return f"{len(slots):,} captures   ·   At start, then every {slots.step} min until minute {slots[-1]}"
    times = ", ".join(map(str, slots[1:]))
    return f"{len(slots)} captures   ·   At start, then {times} min"


@dataclass(frozen=True)
class Coverage:
    expected: int
    missing: tuple
    extras: int
    interval: int

    def summary(self):
        saved = self.expected - len(self.missing)
        extra = f"   ·   {self.extras} extra" if self.extras else ""
        return f"{saved}/{self.expected} scheduled checkpoints recorded{extra}"

    def gaps(self):
        """Group consecutive missed times into ranges of scheduled minutes."""
        if not self.missing:
            return ""
        ranges = []
        first = last = self.missing[0]
        for point in self.missing[1:]:
            if point - last != self.interval:
                ranges.append((first, last))
                first = point
            last = point
        ranges.append((first, last))
        times = ", ".join(str(a//60) if a == b else f"{a//60}–{b//60}" for a, b in ranges)
        if len(self.missing) == 1:
            return f"No saved evidence at scheduled minute {times}."
        return f"No saved evidence at scheduled minutes {times} (every {self.interval//60} min)."


def checkpoint_time(views):
    """All cameras in one submission share a single monotonic timestamp."""
    elapsed = views[0].metrics.get("elapsed_s")
    for view in views:
        stamp = view.metrics.get("elapsed_s")
        if type(stamp) not in (int, float) or stamp != elapsed or not 0 <= stamp < 86400:
            return None
        if "duration_s" in view.metrics:
            duration = view.metrics["duration_s"]
            if type(duration) is not int or not stamp < duration <= 86400:
                return None
    return elapsed


def timing_warning(lecture, coverage):
    if lecture.strict_timing or lecture.paired_timing or lecture.guarded_timing:
        invalid = sum(checkpoint_time(group) is None for group in lecture.checkpoints().values())
        if invalid:
            return (f"Missing or conflicting times excluded {invalid} "
                    f"{'checkpoint' if invalid == 1 else 'checkpoints'} from timed confirmation. "
                    "Check the original evidence.")
    if coverage is None and any("scheduled_s" in v.metrics or "interval_s" in v.metrics
                                for v in lecture.captures):
        return "Schedule coverage unavailable. Check the saved camera times before recording attendance."
    return ""


def lecture_coverage(lecture):
    """Use complete, consistent schedules only. Recovery stops at the last saved view."""
    if not lecture.captures:
        return None
    first = lecture.captures[0].metrics
    interval, duration = first.get("interval_s"), first.get("duration_s")
    if type(interval) is not int or type(duration) is not int or not 0 < interval <= duration <= 86400:
        return None
    elapsed = extras = 0
    saved = set()
    for views in lecture.checkpoints().values():
        stamp = checkpoint_time(views)
        if stamp is None:
            return None
        elapsed = max(elapsed, stamp)
        slot = views[0].metrics.get("scheduled_s")
        manual = views[0].metrics.get("manual")
        for view in views:
            row = view.metrics
            if ("scheduled_s" not in row or row["scheduled_s"] != slot
                    or type(row["scheduled_s"]) is not type(slot)
                    or row.get("manual") is not manual or type(manual) is not bool
                    or type(row.get("interval_s")) is not int or row["interval_s"] != interval
                    or row.get("duration_s") != duration):
                return None
        if slot is None:
            extras += 1
        elif type(slot) is not int or slot != int(stamp // interval) * interval or slot in saved:
            return None
        else:
            saved.add(slot)
    if lecture.stopped_s is not None:
        elapsed = max(elapsed, lecture.stopped_s)
    expected = range(0, min(int(elapsed)+1, duration), interval)
    missing = tuple(t for t in expected if t not in saved)
    return Coverage(len(expected), missing, extras, interval)
