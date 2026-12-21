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
