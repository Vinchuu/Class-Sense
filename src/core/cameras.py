"""Independent camera readers with fresh frames and configurable detection regions."""
from threading import Event, Lock, Thread
from time import monotonic
from urllib.parse import urlsplit

import cv2
import numpy as np


def parse_sources(text):
    if not isinstance(text, str):
        raise ValueError("Enter one camera source per line.")
    sources = []
    for value in text.splitlines():
        value = value.strip()
        if not value:
            continue
        if value.isdecimal():
            source = int(value)
            if source > 2147483647:
                raise ValueError("Camera index is too large.")
        elif urlsplit(value).scheme in ("rtsp", "rtsps", "http", "https") and urlsplit(value).hostname:
            source = value
        else:
            raise ValueError("Enter one USB index or CCTV stream URL per line.")
        if source in sources:
            raise ValueError("Each camera must have a different source.")
        sources.append(source)
    if not sources:
        raise ValueError("Configure at least one camera.")
    return sources


def plaintext_streams(sources):
    return any(isinstance(source, str) and urlsplit(source).scheme in ("http", "rtsp")
               for source in sources)


def parse_zones(text, count):
    zones = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            camera, x, y, width, height = map(int, line.split(","))
        except ValueError as exc:
            raise ValueError("Use camera number, left, top, width, height for each zone.") from exc
        if not (1 <= camera <= count and 0 <= x < x + width <= 100 and 0 <= y < y + height <= 100):
            raise ValueError("Check the camera number and keep zones within 0-100 percent.")
        zones.setdefault(camera, []).append((x, y, width, height))
    return zones


class Camera:
    def __init__(self, source):
        self.source = source
        self.stop = Event()
        self.lock = Lock()
        self.latest = None
        self.updated = 0
        self.retries = 0
        self.fps = None
        self.worker = Thread(target=self.read, daemon=True)
        self.worker.start()

    def close(self):
        self.stop.set()

    def read(self):
        delay = 3
        while not self.stop.is_set():
            cap = None
            try:
                if isinstance(self.source, int):
                    cap = cv2.VideoCapture(self.source, cv2.CAP_DSHOW)
                    if not cap.isOpened():
                        cap.release()
                        cap = cv2.VideoCapture(self.source)
                    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1920)
                    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 1080)
                else:
                    cap = cv2.VideoCapture(self.source, cv2.CAP_FFMPEG, [
                        cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 5000, cv2.CAP_PROP_READ_TIMEOUT_MSEC, 5000])
                while cap.isOpened() and not self.stop.is_set():
                    ok, frame = cap.read()
                    if not ok or frame is None:
                        break
                    with self.lock:
                        now = monotonic()
                        if self.updated and now > self.updated:
                            rate = 1 / (now - self.updated)
                            self.fps = rate if self.fps is None else .9 * self.fps + .1 * rate
                        delay = 3
                        self.latest = frame
                        self.updated = now
            except cv2.error:
                pass
            finally:
                if cap is not None:
                    cap.release()
            with self.lock:
                self.retries += 1
                self.updated = 0
                self.latest = None
                self.fps = None
            self.stop.wait(delay)
            delay = min(delay * 2, 30)

    def health(self):
        with self.lock:
            return dict(retries=self.retries, fps=round(self.fps,1) if self.fps is not None else None)

    def snapshot(self):
        with self.lock:
            return self.latest if monotonic() - self.updated < 3 else None


def zone_rectangles(shape,zones):
    """Unique extra detector crops. The original frame always gets its own pass."""
    height,width = shape[:2]
    if not zones and (max(height,width) > 960 or (max(height,width) >= 640 and min(height,width) >= 240)):
        zones = [(x,y,56,56) for y in (0,44) for x in (0,44)]
    seen = {(0,0,width,height)}
    for x,y,w,h in zones:
        left,top = width*x//100,height*y//100
        right,bottom = width*(x+w)//100,height*(y+h)//100
        rectangle = left,top,right,bottom
        if rectangle in seen or min(right-left,bottom-top)<32:
            continue
        seen.add(rectangle)
        yield rectangle


def distinct_landmarks(faces):
    """Suppress nested tile boxes only when all five landmarks coincide."""
    buckets = {}
    for face in faces:
        points = getattr(face, "kps", None)
        left, top, right, bottom = face.bbox
        if (points is None or np.shape(points) != (5, 2) or not np.isfinite(points).all()
                or not (left <= points[2][0] <= right and top <= points[2][1] <= bottom)
                or np.ptp(points, axis=0).min() < 3):
            yield face
            continue
        points = np.asarray(points, dtype=np.float32)
        # Index by nose position. Check neighboring buckets across rounding boundaries.
        x, y = (int(v // 4) for v in points[2])
        # Larger landmark constellations allow slightly more rounding jitter.
        # Require agreement of all five points, including across tile boundaries.
        tolerance = min(4., max(2., float(np.ptp(points, axis=0).min()) * .10))
        if any(np.max(np.abs(points - previous)) <= min(tolerance, other)
               for i in range(x-1, x+2) for j in range(y-1, y+2)
               for previous, other in buckets.get((i,j), ())):
            continue
        buckets.setdefault((x,y), []).append((points, tolerance))
        yield face


MIN_FACE_SIZE_RECO = 12
MIN_DET_SCORE_RECO = .30


def priority(face, shape):
    """Prefer alignable tile detections over overlapping fragments. Keep raw scores."""
    h, w = shape[:2]
    l, t, r, b = map(int, face.bbox)
    points = getattr(face, "kps", None)
    usable = (face.det_score >= MIN_DET_SCORE_RECO
              and min(min(w, r)-max(0, l), min(h, b)-max(0, t)) >= MIN_FACE_SIZE_RECO
              and np.shape(points) == (5, 2) and np.isfinite(points).all())
    return float(face.det_score) + int(usable)


def dense_tiles(shape, faces, light):
    """Prioritize clusters of distant faces on a 4 by 3 grid."""
    h, w = shape[:2]
    if max(w, h) < 640 or min(w, h) < 240:
        return []
    counts = {}
    for f in faces:
        l, t, r, b = map(float, f.bbox)
        x, y = (l+r)/2, (t+b)/2
        if not (0 <= x < w and 0 <= y < h and f.det_score >= MIN_DET_SCORE_RECO):
            continue
        side = min(r-l, b-t)
        if 6 <= side < max(20, max(w, h)/90):
            key = int(4*x/w), int(3*y/h)
            counts[key] = counts.get(key, 0) + 1
    rectangles = []
    for col, row in sorted(counts, key=lambda k: (-counts[k], k)):
        if counts[col, row] < 3:
            break
        left = max(0, min(w-w//3, (2*col+1)*w//8 - w//6))
        top = max(0, min(h-2*h//5, (2*row+1)*h//6 - h//5))
        rectangles.append((left, top, left+w//3, top+2*h//5))
        if len(rectangles) == (1 if light else 2):
            break
    return rectangles


def fallback_tiles(frame, light):
    """If all normal passes miss, probe detailed areas of HD scenes once."""
    h, w = frame.shape[:2]
    if max(h, w) < 1280 or min(h, w) < 720:
        return []
    gray = cv2.cvtColor(cv2.resize(frame, (480, 300), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
    energy = cv2.convertScaleAbs(cv2.Laplacian(gray, cv2.CV_16S))
    scores = [(cv2.mean(energy[y:y+100, x:x+160])[0], x, y)
              for x in range(0, 480, 160) for y in range(0, 300, 100)]
    return [(x*w//480, y*h//300, (x+160)*w//480, (y+100)*h//300)
            for score, x, y in sorted(scores, reverse=True)[:1 if light else 2] if score >= 3]


def tile_faces(model, frame, rectangles):
    for left,top,right,bottom in rectangles:
        for face in model.get(frame[top:bottom, left:right].copy()):
            # InsightFace 0.2.1 returns immutable named tuples.
            box = face.bbox + np.array([left, top, left, top])
            if hasattr(face, "_replace"):
                face = face._replace(bbox=box, kps=face.kps + [left, top] if face.kps is not None else None)
            else:
                face.bbox = box
                if getattr(face, "kps", None) is not None:
                    face.kps = face.kps + [left, top]
            yield face


def merge(faces, shape, original=0):
    if not faces:
        return []
    boxes = np.array([f.bbox for f in faces], dtype=np.float32)
    boxes[:, 2:] -= boxes[:, :2]
    kept = cv2.dnn.NMSBoxes(boxes.tolist(), [priority(f, shape) + (2 if i < original else 0) for i, f in enumerate(faces)], 0.0, .4)
    return list(distinct_landmarks(faces[i] for i in np.asarray(kept).flatten()))


def detect(model, frame, balanced, zones):
    """Keep ordinary matches ahead of supplemental proposals from smaller crops."""
    from core.performance import LIGHT
    faces = list(model.get(frame))
    if not balanced:
        return faces
    tiles = list(zone_rectangles(frame.shape, zones))
    faces.extend(tile_faces(model, frame, tiles))
    base = merge(faces, frame.shape)
    detail = [] if zones else dense_tiles(frame.shape, base, LIGHT)
    if not base and not zones:
        detail = fallback_tiles(frame, LIGHT)
    if not detail:
        return base
    from time import perf_counter
    started = perf_counter()
    try:
        more = list(tile_faces(model, frame, detail))
    except (cv2.error, RuntimeError, ValueError):
        import logging
        logging.getLogger(__name__).warning("Detail pass failed", exc_info=True)
        return base
    result = merge(base + more, frame.shape, len(base))
    if hasattr(model, "detail_ids"):
        model.detail_ms = (perf_counter()-started)*1000
        model.detail_tiles = len(detail)
        model.detail_ids = {id(f) for f in result} & {id(f) for f in more}
    return result
