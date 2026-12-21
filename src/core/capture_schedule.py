"""Lecture checkpoints on a fixed monotonic timeline, in seconds."""
from dataclasses import dataclass


@dataclass
class CaptureSchedule:
    start: float
    duration: int
    interval: int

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
        elapsed = int(now - self.start)
        due = self.submitted(now)
        return dict(elapsed_s=elapsed, interval_s=self.interval, duration_s=self.duration,
                    scheduled_s=elapsed // self.interval * self.interval if due else None,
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


def lecture_coverage(lecture):
    """Count intervals with saved evidence once across cameras.

    Old drafts and single uploads have no schedule. A recovered draft can
    establish elapsed time only up to the last saved capture.
    """
    points = [views[0].metrics for views in lecture.checkpoints().values()]
    if not points or any("scheduled_s" not in row for row in points):
        return None
    interval, duration = points[0]["interval_s"], points[0]["duration_s"]
    elapsed = max(row["elapsed_s"] for row in points)
    if lecture.stopped_s is not None:
        elapsed = max(elapsed, lecture.stopped_s)
    expected = range(0, min(elapsed+1, duration), interval)
    saved = {row["scheduled_s"] for row in points}
    missing = tuple(t for t in expected if t not in saved)
    extras = sum(row["scheduled_s"] is None for row in points)
    return Coverage(len(expected), missing, extras, interval)
