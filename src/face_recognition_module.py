#!/usr/bin/env python3
"""
Face Recognition Module (InsightFace ArcFace Engine with Quality Gating & Multi-Embedding Database)

Adopted from face-reco:
- InsightFace FaceAnalysis (buffalo_l: SCRFD detector + ArcFace recognizer with 5-point alignment)
- Pre-recognition Quality Gating for enrollment
- Protected SQLite references and optional legacy embeddings
- Top-k mean similarity ranking & margin-based matching
- Ambiguous observations require review
"""

import logging
from time import perf_counter
import cv2
import numpy as np
from typing import Any, Tuple, List
from core.inference import LocalAnalysis, Regions, embed_crops, norm_crop
from core.quality import Stability, features, second_view, upper_face_detail, upper_face_views, check_support, supports_update

from pathlib import Path
from zipfile import BadZipFile
from core.database import FaceDatabase
from core.presentation import PresentationCheck
from core.analysis import inspect_view
from core.regions import assess, mark_grid, region_index, LABELS
from core.registry import unit
from core.terms import Terms
from core.cameras import detect, MIN_FACE_SIZE_RECO, MIN_DET_SCORE_RECO
from threading import Lock, RLock
from functools import wraps
from collections import Counter
from core.attendance import Capture, Detection, Lecture, Policy

logger = logging.getLogger(__name__)

# --- Quality Gating & Matching Tunables ---
MIN_DET_SCORE_ENROLL = 0.45    # SCRFD detection confidence for enrollment
MIN_FACE_WIDTH_ENROLL = 80     # Minimum face bounding box width in pixels for enrollment
BLUR_THRESHOLD_ENROLL = 20.0   # Laplacian variance threshold for enrollment
MAX_YAW_DEGREES_ENROLL = 45.0  # Max yaw angle estimated from 5-point landmarks for enrollment


def gallery_access(method):
    @wraps(method)
    def synchronized(self, *args, **kwargs):
        with self.gallery_lock:
            return method(self, *args, **kwargs)
    return synchronized


class FaceRecognitionModule:
    """InsightFace SCRFD and ArcFace recognition engine."""
    gallery_lock = RLock()

    def __init__(self, ctx_id: int = -1, det_size: Tuple[int, int] = (640, 640), *,
                 experiment_root: Path | None = None):
        if experiment_root is None:
            import config
            data_dir = config.DATA_DIR
            encodings = config.ENCODINGS_FILE
            self.database_path = str(config.STUDENT_DATASET_DIR)
            base = config.BASE_DIR
        else:
            # An offline trial must never reuse a register, even after a failed run.
            data_dir = Path(experiment_root)
            data_dir.mkdir(exist_ok=False)
            encodings = data_dir / "empty.pkl"
            self.database_path = str(data_dir / "student_dataset")
            base = Path(__file__).resolve().parents[1]

        try:
            # Initialize InsightFace FaceAnalysis directly (SCRFD + ArcFace)
            self.app = LocalAnalysis(base / "models" / "buffalo_l")
            self.app.prepare(ctx_id=ctx_id, det_size=det_size)
            
            # Initialize Multi-Embedding Database
            self.lock = Lock()
            self.gallery_lock = RLock()
            self.screen = PresentationCheck()
            try:
                from core.model_versions import selected
                self.stability = Stability() if experiment_root is not None else selected(data_dir/"stability_versions")
            except (OSError, ValueError, KeyError, BadZipFile, EOFError):
                logger.warning("Stability estimate unavailable", exc_info=experiment_root is None)
                self.stability = None
            self.db = FaceDatabase(db_path=encodings)
            self.main_legacy = self.db.data.copy()
            self.terms = Terms(data_dir)
            self.registry = self.terms.active()
            self.legacy = {} if self.registry.term else self.main_legacy
            self.refresh_gallery()
            logger.info("Face Recognition Engine Initialized (InsightFace buffalo_l with Group Photo Detection)")
        except Exception as e:
            if experiment_root is not None and type(e).__module__.startswith("onnxruntime."):
                raise ValueError(f"Cannot initialize offline recognition models. {e}") from e
            logger.error(f"Failed to initialize Face Recognition Engine: {e}", exc_info=True)
            raise

    # -------------------- QUALITY FILTERING --------------------

    @staticmethod
    def _blur_score(face_crop: np.ndarray) -> float:
        """Calculate Laplacian variance to assess image blur."""
        if face_crop is None or face_crop.size == 0:
            return 0.0
        gray = cv2.cvtColor(face_crop, cv2.COLOR_BGR2GRAY)
        return cv2.Laplacian(gray, cv2.CV_64F).var()

    @staticmethod
    def _estimate_yaw(landmarks: np.ndarray) -> float:
        """
        Rough yaw estimate from 5-point landmarks (eyes, nose, mouth corners)
        using left/right eye-to-nose distance asymmetry.
        """
        left_eye, right_eye, nose = landmarks[0], landmarks[1], landmarks[2]
        left_dist = np.linalg.norm(nose - left_eye)
        right_dist = np.linalg.norm(nose - right_eye)
        ratio = (left_dist - right_dist) / (left_dist + right_dist + 1e-6)
        return float(abs(ratio) * 90)

    @staticmethod
    def photo_quality(size, focus, light, confidence, yaw):
        """Heuristic capture quality only. It does not estimate identity or attendance."""
        parts = {
            "Move closer": size / 180,
            "Hold still for sharper focus": focus / 110,
            "Use more even lighting": 1 - abs(light-130) / 120,
            "Keep the face fully visible": confidence,
            "Turn slightly toward the camera": 1 - max(0,yaw-18) / 45,
        }
        scores = {hint:float(np.clip(value,0,1)) for hint,value in parts.items()}
        weakest = min(scores,key=scores.get)
        return round(100*sum(scores.values())/len(scores)), (weakest if scores[weakest]<.65 else "Clear photo")

    def enrollment_vector(self, frame, with_quality=False, with_crop=False):
        """Reject invalid references before running the more expensive ArcFace network."""
        if frame is None or not frame.size:
            raise ValueError("Cannot read the photo. Choose a different file.")
        with self.lock:
            faces = Regions(self.app).get(frame)
            if not faces:
                raise ValueError("No face found. Face the camera and check the light.")
            if len(faces) != 1:
                raise ValueError("Multiple faces found. Keep only one person in view.")
            face = faces[0]
            x1,y1,x2,y2 = face.bbox.astype(int)
            crop = frame[max(0,y1):max(0,y2),max(0,x1):max(0,x2)]
            if not crop.size or min(crop.shape[:2]) < MIN_FACE_WIDTH_ENROLL:
                raise ValueError("Face too small. Move closer to the camera.")
            if face.det_score < MIN_DET_SCORE_ENROLL or face.kps is None or not np.isfinite(face.kps).all():
                raise ValueError("Keep both eyes and the entire face visible.")
            light = float(crop.mean())
            if light < 30:
                raise ValueError("Face too dark. Add light from the front.")
            if light > 230:
                raise ValueError("Too bright. Move away from direct light.")
            focus = self._blur_score(crop)
            if focus < BLUR_THRESHOLD_ENROLL:
                raise ValueError("Photo blurred. Hold still and check focus.")
            yaw = self._estimate_yaw(face.kps)
            if yaw > MAX_YAW_DEGREES_ENROLL:
                raise ValueError("Turn back slightly toward the camera.")
            aligned = norm_crop(frame,landmark=face.kps)
            vector = embed_crops(self.app.models["recognition"], [aligned])[0]
            if with_quality:
                rating = self.photo_quality(min(crop.shape[:2]),focus,light,face.det_score,yaw)
                if with_crop:
                    pad = int(.30*max(x2-x1,y2-y1))
                    return vector,rating,frame[max(0,y1-pad):y2+pad,max(0,x1-pad):x2+pad].copy()
                return vector,rating
            return vector

    # -------------------- IDENTITY MATCHING --------------------

    @gallery_access
    def switch_term(self, name):
        target = self.terms.open(name)
        originals,recent = target.gallery()
        labels = {key:s.label for key,s in target.students().items()}
        self.terms.activate(name)
        self.registry = target
        self.originals,self.recent,self.labels = originals,recent,labels
        self.legacy = {} if target.term else self.main_legacy
        self.db.data = {**self.legacy,**originals}

    @gallery_access
    def refresh_gallery(self):
        originals, recent = self.registry.gallery()
        self.originals = originals
        self.recent = recent
        self.labels = {key: student.label for key, student in self.registry.students().items()}
        self.db.data = {**self.legacy, **originals}

    @gallery_access
    def gallery_snapshot(self):
        return self.originals.copy(), self.recent.copy(), self.labels.copy()

    @gallery_access
    def refresh_student(self, student_id):
        """Decrypt only the changed profile, even for a large college gallery."""
        originals, recent = self.registry.gallery(student_id)
        student = self.registry.student(student_id)
        for target, updated in ((self.originals, originals), (self.recent, recent)):
            if student_id in updated:
                target[student_id] = updated[student_id]
            else:
                target.pop(student_id, None)
        if student:
            self.labels[student_id] = student.label
        else:
            self.labels.pop(student_id, None)
        self.db.data = {**self.legacy, **self.originals}

    @gallery_access
    def identify(self, probe_embedding, roster=None, policy=None):
        policy = policy or Policy()
        ranked = self.db.best_match(probe_embedding, top_k=3, roster=roster)
        return self.resolve(probe_embedding, policy, ranked)

    def resolve(self, probe_embedding, policy, ranked):
        name, score, decision = policy.decide(ranked)
        # Only assist a separated candidate already supported by original photos.
        if decision == "review" and name in self.recent:
            probe = unit(probe_embedding)
            from core.quality import stable_updates
            recent = self.recent[name]
            if len(recent) >= 6:
                recent = stable_updates(self.originals.get(name, ()), recent, policy)
            similarity = max((float(v @ probe) for v in recent), default=-1.)
            if similarity >= policy.strong:
                return name, score, "adaptive"
        return name, score, decision

    @gallery_access
    def suggestions(self, lecture):
        from core.capture_schedule import checkpoint_time
        stamps = {point: checkpoint_time(group) for point, group in lecture.checkpoints().items()}
        confirmed = lecture.results(adaptive=False)
        observations = {}
        for capture in lecture.captures:
            for face in capture.detections:
                if (face.decision == "strong" and face.sample is not None and not face.flagged
                        and face.original_score is None and confirmed.get(face.student) == "Present"
                        and stamps.get(capture.checkpoint) is not None):
                    if not supports_update(
                            self.originals.get(face.student, ()), face.sample, lecture.policy):
                        continue
                    observations.setdefault(face.student, []).append((face, capture))
        possible = []
        for name, items in observations.items():
            if len(items) < 2 or name not in self.originals:
                continue
            known = self.originals[name] + self.recent.get(name, [])
            for face, capture in items:
                if max(float(v @ face.sample) for v in known) >= .92:
                    continue
                if not any(abs(stamps[other_capture.checkpoint] - stamps[capture.checkpoint]) >= 60 and
                           other.sample @ face.sample >= lecture.policy.strong
                           for other, other_capture in items):
                    continue
                possible.append((name, face, capture))
        selected = set()
        for offset in range(0, len(possible), 64):
            batch = possible[offset:offset+64]
            rankings = self.db.candidates([face.sample for _, face, _ in batch])
            for (name, face, capture), ranked in zip(batch, rankings):
                best, _, decision = lecture.policy.decide(ranked)
                if name not in selected and best == name and decision == "strong":
                    selected.add(name)
                    yield name, face, capture

    def _quality_regions(self, image, faces):
        height, width = image.shape[:2]
        detections, valid, regions = [], [], {}
        for face in faces:
            left, top, right, bottom = face.bbox.astype(int)
            box = (max(0, int(left)), max(0, int(top)), min(width, int(right)), min(height, int(bottom)))
            x1, y1, x2, y2 = box
            size = min(x2 - x1, y2 - y1)
            detection = Detection(box, None, 0, "poor quality")
            detections.append(detection)
            reliable = (face.det_score >= MIN_DET_SCORE_RECO and face.kps is not None
                        and np.isfinite(face.kps).all())
            usable, blur = assess(image, box, reliable, regions, minimum=MIN_FACE_SIZE_RECO,
                                  focus_limit=BLUR_THRESHOLD_ENROLL)
            if MIN_FACE_SIZE_RECO <= size < 24:
                regions[LABELS[region_index(box, width, height)]]["distant"] += 1
            if usable:
                valid.append((face, detection, size >= 80 and face.det_score >= .8 and blur >= 60))
        return detections, valid, regions

    def framing(self, image, balanced, zones, *, include_regions=False):
        """Detect only. No embeddings, identity lookups or stored photos."""
        with self.lock:
            faces = detect(Regions(self.app), image, balanced, zones)
        detections, valid, regions = self._quality_regions(image, faces)
        usable = {id(record) for _,record,_ in valid}
        annotated = image.copy()
        if include_regions:
            mark_grid(annotated)
        thickness = max(2, round(image.shape[1]/500))
        for record in detections:
            left,top,right,bottom = record.box
            color = (112,225,134) if id(record) in usable else (36,162,255)
            cv2.rectangle(annotated,(left,top),(right,bottom),color,thickness)
        result = annotated, len(usable), len(detections)
        return (*result, regions) if include_regions else result

    @gallery_access
    def observe(self, image, lecture, timestamp, camera=1, checkpoint=0):
        if image is None or not image.size:
            raise ValueError("Image could not be read.")
        started = perf_counter()
        with self.lock:
            detector = Regions(self.app)
            faces = detect(detector, image, lecture.balanced, lecture.zones.get(camera, []))
            detected = perf_counter()
            detections, valid, regions = self._quality_regions(image, faces)
            model = self.app.models["recognition"]
            aligned, vectors, inputs = [], [], []
            # Twelve is divisible by every supported CPU batch size. Keep pixels
            # only when a subsequent mirror or mask retry might need them.
            for start in range(0, len(valid), 12):
                crops = [norm_crop(image, landmark=face.kps) for face, _, _ in valid[start:start+12]]
                batch = embed_crops(model, crops)
                vectors.extend(batch)
                if lecture.retry_mirror or lecture.retry_covered:
                    aligned.extend(crops)
                if self.stability is not None and inputs is not None:
                    try:
                        inputs.extend(features(c,v) for c,v in zip(crops, batch, strict=True))
                    except (ValueError, cv2.error):
                        logger.warning("Could not measure face quality", exc_info=True)
                        inputs = None
                del crops
        embedded = perf_counter()
        rankings = self.db.candidates(vectors, lecture.roster)
        for (region, detection, eligible), vector, ranked in zip(valid, vectors, rankings, strict=True):
            detection.student, detection.score, detection.decision = self.resolve(vector, lecture.policy, ranked)
            if id(region) in detector.detail_ids and detection.decision == "strong":
                detection.decision = "probable"
            if detection.decision == "ambiguous" and len(ranked) > 1:
                detection.rival = ranked[1][0]
            if detection.decision == "strong" and eligible:
                detection.sample = unit(vector)

        # The quality model is advisory. It cannot promote or suppress a match.
        if self.stability is not None and inputs:
            try:
                quality = self.stability.predict(inputs)
                for (_,face,_),value in zip(valid,quality,strict=True):
                    face.stability = round(float(value), 4)
            except (ValueError, cv2.error):
                logger.warning("Could not estimate face quality", exc_info=True)

        occurrences = Counter(d.student for d in detections if d.student)
        retries = []
        if lecture.retry_mirror:
            retries = [i for i,(_,d,_) in enumerate(valid)
                       if d.decision in ("review","adaptive") and occurrences[d.student]==1]
        if retries:
            try:
                with self.lock:
                    mirrors = embed_crops(model, (cv2.flip(aligned[i], 1) for i in retries))
                combined = [unit(unit(vectors[i])+unit(m)) for i,m in zip(retries,mirrors,strict=True)]
                mirrored_ranks = self.db.candidates(mirrors,lecture.roster)
                combined_ranks = self.db.candidates(combined,lecture.roster)
                for i,mirror,pooled in zip(retries,mirrored_ranks,combined_ranks,strict=True):
                    updated = second_view(lecture.policy,rankings[i],mirror,pooled)
                    if updated is not None:
                        d = valid[i][1]
                        d.original_score, d.score, d.decision = d.score, updated, "probable"
            except Exception:
                logger.exception("Secondary recognition unavailable. Keeping primary results.")
        mirror_support = sum(d.original_score is not None for d in detections)
        covered, supported, masked_runs = [], 0, 0
        if lecture.retry_covered:
            covered = [i for i, (_, d, _) in enumerate(valid)
                       if d.decision == "review" and occurrences[d.student] == 1]
        eligible_count = len(covered)
        covered = [i for i in covered if upper_face_detail(aligned[i], BLUR_THRESHOLD_ENROLL)]
        if covered:
            try:
                for offset in range(0, len(covered), 8):
                    batch = covered[offset:offset+8]
                    views = [upper_face_views(aligned[i]) for i in batch]
                    with self.lock:
                        first_vectors = embed_crops(model, [pair[0] for pair in views])
                    masked_runs += len(batch)
                    first = self.db.candidates(first_vectors, lecture.roster)
                    # Both retries must pass independently. Skip the mirror when the first fails.
                    retry = []
                    for i, pair, rank in zip(batch, views, first, strict=True):
                        key, _, status = lecture.policy.decide(rank)
                        if key == valid[i][1].student and status in ("strong", "probable"):
                            retry.append((i, rank, pair[1]))
                    if not retry:
                        continue
                    with self.lock:
                        second_vectors = embed_crops(model, [item[2] for item in retry])
                    masked_runs += len(retry)
                    second = self.db.candidates(second_vectors, lecture.roster)
                    for (i, a, _), b in zip(retry, second, strict=True):
                        if second_view(lecture.policy, rankings[i], a, b) is not None:
                            d = valid[i][1]
                            d.original_score, d.score, d.decision = d.score, min(a[0][1], b[0][1]), "probable"
                            supported += 1
            except Exception:
                logger.exception("Masked retry unavailable. Retaining existing decisions.")
        from core.quality import recovery_candidates
        detail_runs = recovered = 0
        try:
            pending = recovery_candidates(lecture, valid, aligned, BLUR_THRESHOLD_ENROLL)
            pending = [(i, pair) for i, pair in pending if occurrences[valid[i][1].student] == 1]
            if pending:
                detail_runs = len(pending)
                with self.lock:
                    derived = embed_crops(model, (view for _, pair in pending for view in pair))
                ranks = self.db.candidates(derived, lecture.roster)
                for (i, _), left, right in zip(pending, ranks[::2], ranks[1::2], strict=True):
                    if second_view(lecture.policy, rankings[i], left, right) is not None:
                        face = valid[i][1]
                        face.original_score = face.score
                        face.score = min(left[0][1], right[0][1])
                        face.decision = "probable"
                        recovered += 1
        except Exception:
            logger.exception("Detail retry unavailable. Keeping primary results.")
        held = 0
        if lecture.photo_consensus and valid:
            held = check_support(lecture, [d for _, d, _ in valid], vectors, self.originals)
        conflicts = set()
        if lecture.roster_check and valid:
            conflicts = self.db.roster_conflicts(vectors, [d for _, d, _ in valid],
                                                 lecture.roster, self.originals, lecture.policy,
                                                 guard_margin=lecture.guarded_timing)
            for i in conflicts:
                record = valid[i][1]
                record.decision = "roster conflict"
                record.sample = None
        del aligned
        screening = self.screen.check(image, detections) if lecture.live else "Uploaded image"
        annotated = image.copy()
        for number, detection in enumerate(detections, 1):
            if detection.student and occurrences[detection.student] > 1:
                detection.decision = "conflict"
            x1, y1, x2, y2 = detection.box
            color = (30, 180, 30) if detection.decision == "strong" else (0, 170, 255)
            if detection.flagged:
                color = (65, 65, 225)
                detection.sample = None
            cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)
            cv2.putText(annotated, str(number), (x1, max(16, y1 - 3)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2)
        ok, jpeg = cv2.imencode(".jpg", annotated, [cv2.IMWRITE_JPEG_QUALITY, 85])
        if not ok:
            raise ValueError("Could not encode capture evidence.")
        stability = [d.stability for d in detections if d.stability is not None]
        metrics = dict(inspect_view(image, detections, region_quality=regions), screening=screening,
                       stability=round(float(np.median(stability)), 3) if stability else None,
                       retries_detail=detail_runs, supported_detail=recovered,
                       retries_mirror=len(retries), supported_mirror=mirror_support,
                       weak_support=held, photo_consensus=lecture.photo_consensus,
                       roster_check=lecture.roster_check, roster_conflicts=len(conflicts),
                       masked_low_detail=eligible_count-len(covered),
                       masked_embeddings=masked_runs, retries_covered=len(covered), supported_covered=supported,
                       mirror_enabled=lecture.retry_mirror,
                       mode="Balanced" if lecture.balanced else "Fast",
                       detect_ms=round(1000*(detected-started), 2),
                       embed_ms=round(1000*(embedded-detected), 2),
                       total_ms=round(1000*(perf_counter()-started), 2),
                       detail_ms=round(detector.detail_ms, 2),
                       detail_tiles=detector.detail_tiles, detail_faces=len(detector.detail_ids),
                       embedded=len(vectors))
        if stability and metrics["stability"] < .60:
            metrics["warnings"].append("Low estimated face stability")
        return Capture(timestamp, detections, jpeg.tobytes(), camera, checkpoint, metrics), annotated

    def recognize_faces(self, image_path, return_annotated=False):
        roster = tuple(self.get_all_students())
        if not roster:
            return ({}, None) if return_annotated else {}
        lecture = Lecture("", roster, Policy(), "")
        capture, image = self.observe(cv2.imread(str(image_path)), lecture, "")
        lecture.captures.append(capture)
        results = lecture.results()
        return (results, image) if return_annotated else results

    # -------------------- HELPER METHODS --------------------

    @gallery_access
    def get_all_students(self) -> List[str]:
        """Return list of student keys/names enrolled in DB."""
        return list(self.db.get_all_students().keys())

    def is_trained(self) -> bool:
        """Check if database has enrolled students."""
        return self.db.get_student_count() > 0

