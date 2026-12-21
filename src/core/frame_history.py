"""Worker-only exact duplicate screening for a single live lecture."""
from hashlib import sha256

import numpy as np


class FrameHistory:
    def __init__(self):
        self._recorded = set()

    def identify(self, camera, frame):
        """Use decoded pixels so a fresh array with old content is still detected."""
        pixels = np.ascontiguousarray(frame)
        key = (camera, pixels.shape, pixels.dtype.str, sha256(pixels).digest())
        return None if key in self._recorded else key

    def recorded(self, key):
        """Commit only when recognition returned a usable view."""
        self._recorded.add(key)
