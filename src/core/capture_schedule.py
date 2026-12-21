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
