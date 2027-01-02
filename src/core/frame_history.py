"""Worker-only frame checks for a single live lecture."""
from collections import deque
from hashlib import sha256

import cv2
import numpy as np


class FrameHistory:
    def __init__(self):
        self._recorded = {}
        self._recent = {}

    def compare_scene(self, camera, checkpoint, frame):
        """Remember only successful views. Similarity is advisory, never a rejection."""
        height, width = frame.shape[:2]
        if height < 80 or width < 96 or frame.dtype != np.uint8:
            return None
        # Keep the central band so a clock overlay alone cannot hide a frozen feed.
        band = frame[height//10:height-height//10]
        reduced = cv2.resize(band, (96, 56), interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(reduced, cv2.COLOR_BGR2GRAY)
        if gray.std() < 12:
            return None
        recent = self._recent.setdefault(camera, deque(maxlen=8))
        match = None
        brightness = cv2.mean(gray)[0]
        for point, shape, earlier in reversed(recent):
            if point >= checkpoint or shape != frame.shape:
                continue
            # Compensate for a small uniform exposure shift. Saturate at
            # sensor limits and keep the local movement veto below.
            offset = round(brightness - cv2.mean(earlier)[0])
            if abs(offset) > 12:
                continue
            adjusted = cv2.add(earlier, offset) if offset else earlier
            delta = cv2.absdiff(gray, adjusted)
            # A local change such as one moving head can vanish in a room average.
            if delta.mean() <= .85 and delta.max() <= 8:
                match = point
                break
        recent.append((checkpoint, frame.shape, gray))
        return match

    def inspect(self, camera, frame, checkpoint, zones=()):
        """Return a pending key or the camera and checkpoint that supplied the pixels."""
        pixels = np.ascontiguousarray(frame)
        fingerprint = (pixels.shape, pixels.dtype.str, sha256(pixels).digest())
        regions = frozenset(zones)
        for source, point, previous in self._recorded.get(fingerprint, ()):
            # Without a checkpoint, callers can only check a single stream.
            if source == camera or (checkpoint is not None and point is not None
                                    and (point != checkpoint or previous == regions)):
                return None, (source, point)
        return (fingerprint, camera, checkpoint, regions), None

    def identify(self, camera, frame):
        return self.inspect(camera, frame, None)[0]

    def recorded(self, key):
        """Commit only when recognition returned a usable view."""
        fingerprint, camera, point, regions = key
        self._recorded.setdefault(fingerprint, []).append((camera, point, regions))
