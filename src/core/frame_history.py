"""Worker-only exact duplicate screening for a single live lecture."""
from hashlib import sha256

import numpy as np


class FrameHistory:
    def __init__(self):
        self._recorded = {}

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
