"""In-memory gallery with optional protected vector persistence."""
import json
import logging
from tempfile import NamedTemporaryFile
from core.protection import protect, unprotect, PREFIX
import numpy as np
from pathlib import Path
from typing import Dict, Optional

logger = logging.getLogger(__name__)


def five_reference_mean(scores):
    """Mean of the best three of five, keeping the original ascending sum order."""
    a, b, c, d, e = np.moveaxis(scores, 2, 0)
    high, low = np.maximum, np.minimum
    # Sort two pairs, then merge the pairs into three descending winners.
    left, right = high(a,b), high(c,d)
    first = high(left, right)
    middle, other = low(left, right), high(low(a,b), low(c,d))
    second = high(middle, other)
    third = high(low(middle, other), low(low(a,b), low(c,d)))
    # Insert the fifth score. Do not change the rounding at policy thresholds.
    return (low(second, high(third,e)) + high(second, low(first,e)) + high(first,e)) / 3


class FaceDatabase:
    """Protected face embedding database supporting multiple embeddings per identity."""
    
    MAX_EMBEDDINGS_PER_IDENTITY = 20

    def __init__(self, db_path="database/students.pkl"):
        """
        Initialize database.
        
        Args:
            db_path: Base path for a protected vector store
        """
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.data: Dict[str, list] = {}  # student_key -> list[np.ndarray]
        self.load_database()
    
    def load_database(self):
        # A legacy pickle can execute code. Leave it intact for offline recovery.
        self.data = {}
        self.store = self.db_path.with_suffix(".vectors")
        if not self.store.exists():
            if self.db_path.is_file():
                logger.warning("Legacy embeddings skipped. Re-enroll legacy-only students in the register.")
            return
        raw = self.store.read_bytes()
        if not raw.startswith(PREFIX):
            raise ValueError("Unprotected gallery file.")
        for key, rows in json.loads(unprotect(raw)).items():
            vectors = np.asarray(rows, dtype=np.float32)
            if vectors.ndim != 2 or vectors.shape[1] != 512 or not np.isfinite(vectors).all():
                raise ValueError("Invalid saved embeddings.")
            self.data[key] = list(vectors)

    def save_database(self):
        payload = {key: np.asarray(rows).tolist() for key, rows in self.data.items() if len(rows)}
        raw = protect(json.dumps(payload, allow_nan=False).encode())
        with NamedTemporaryFile(dir=self.store.parent, delete=False) as stream:
            temp = Path(stream.name)
        try:
            temp.write_bytes(raw)
            temp.replace(self.store)
        finally:
            temp.unlink(missing_ok=True)

    @staticmethod
    def _normalize(emb: np.ndarray) -> np.ndarray:
        norm = np.linalg.norm(emb)
        if norm == 0:
            return emb
        return emb / norm

    def add_embedding(self, student_key: str, embedding: np.ndarray):
        """
        Add one normalized embedding sample for a student identity.
        Caps stored list size at MAX_EMBEDDINGS_PER_IDENTITY.
        """
        if not isinstance(embedding, np.ndarray):
            embedding = np.array(embedding)
        embedding = self._normalize(embedding.astype(np.float32))

        self.data.setdefault(student_key, [])
        self.data[student_key].append(embedding)

        if len(self.data[student_key]) > self.MAX_EMBEDDINGS_PER_IDENTITY:
            self.data[student_key] = self.data[student_key][-self.MAX_EMBEDDINGS_PER_IDENTITY:]

    def add_student(self, name: str, roll: str, embedding: np.ndarray):
        """
        Add or update a student embedding in the database.
        
        Args:
            name: Student name
            roll: Student roll number
            embedding: Face embedding vector (normalized)
        """
        key = f"{roll}_{name}" if roll else name
        self.add_embedding(key, embedding)
        logger.debug("Gallery membership changed")

    @staticmethod
    def _normalize_batch(probes):
        probes = np.asarray(probes, dtype=np.float32)
        return probes / np.maximum(np.linalg.norm(probes, axis=1, keepdims=True), 1e-12)

    def _scores(self, probes, roster, top_k, peaks=None):
        return self._normalized_scores(self._normalize_batch(probes), roster, top_k, peaks)

    def _normalized_scores(self, normalized, roster, top_k, peaks=None):
        grouped = {}
        for key in self.data if roster is None else roster:
            samples = self.data.get(key)
            if samples:
                grouped.setdefault(len(samples), []).append(key)
        names, blocks = [], []
        for size, keys in grouped.items():
            # Slice only enrollment (one to five probes). Keep the original matrix
            # dimensions for lecture scores and group before slicing for stable ties.
            limit = 256 if peaks is not None and len(normalized) <= 5 else len(keys)
            for start in range(0, len(keys), limit):
                chunk = keys[start:start+limit] if len(keys) > limit else keys
                references = np.asarray([self.data[key] for key in chunk], dtype=np.float32)
                scores = normalized @ references.reshape(-1, references.shape[-1]).T
                del references
                scores = scores.reshape(len(normalized), len(chunk), size)
                if peaks is not None:
                    winner = int(scores[-1].argmax())
                    peaks.append((float(scores[-1].flat[winner]), chunk[winner // size]))
                if size == 5 and top_k == 3 and scores.size >= 4096:
                    blocks.append(five_reference_mean(scores))
                else:
                    scores.sort(axis=2)
                    blocks.append(scores[:, :, -top_k:].mean(axis=2))
                names.extend(chunk)
                del scores
        if len(blocks) == 1:
            return names, blocks[0]
        return names, np.hstack(blocks) if blocks else np.empty((len(normalized), 0))

    def rank_batch(self, probes, roster=None, top_k=3, *, limit=None):
        """Preserve stable tie order and avoid building unused candidate tuples."""
        if not len(probes):
            return []
        names, scores = self._scores(probes, roster, top_k)
        if limit == 2 and scores.shape[1] > 2 and np.isfinite(scores).all():
            # argmax selects the first tie, matching stable descending order.
            rows = np.arange(len(scores))
            winner = scores.argmax(axis=1)
            best = scores[rows, winner]
            scores[rows, winner] = -np.inf
            runner = scores.argmax(axis=1)
            return [[(names[i], a), (names[j], b)] for i, j, a, b in
                    zip(winner.tolist(), runner.tolist(), best.tolist(), scores[rows, runner].tolist())]
        order = np.argsort(-scores, axis=1, kind="stable")[:, :limit]
        return [list(zip([names[i] for i in indices], row[indices].tolist()))
                for row, indices in zip(scores, order.tolist())]

    def roster_conflicts(self, probes, detections, roster, enrolled, policy, *, guard_margin=False):
        """Return only conflicting probe positions. Never propose outside identities."""
        selected = set(roster)
        eligible = [i for i, d in enumerate(detections)
                    if d.student in selected and d.decision in ("strong", "probable", "adaptive")]
        if not eligible:
            return set()
        outside = [k for k in enrolled if k not in selected and self.data.get(k)]
        if not outside:
            return set()
        conflicts = set()
        for start in range(0, len(eligible), 256):
            batch = eligible[start:start+256]
            vectors = self._normalize_batch([probes[i] for i in batch])
            # Compare original scores even after an optional image retry.
            scores = np.array([detections[i].score if detections[i].original_score is None
                               else detections[i].original_score for i in batch])
            held = np.zeros(len(batch), dtype=bool)
            for offset in range(0, len(outside), 256):
                _, matrix = self._normalized_scores(vectors, outside[offset:offset+256], 3)
                peaks = matrix.max(axis=1)
                close = (scores - peaks < policy.margin) if guard_margin else (peaks >= scores)
                held |= (peaks >= policy.match) & close
                if held.all():
                    break
            conflicts.update(batch[j] for j in np.flatnonzero(held))
        return conflicts

    def enrollment_matches(self, probes, *, include_owner=False):
        """Share the gallery pass for exact-photo detection and identity consensus."""
        peaks = []
        names, scores = self._scores(probes, None, 3, peaks)
        order = np.argsort(-scores, axis=1, kind="stable")[:, :2]
        rankings = [[(names[i],float(row[i])) for i in indices] for row,indices in zip(scores,order)]
        peak, owner = max(peaks, key=lambda pair: pair[0], default=(0., None))
        return (rankings, peak, owner) if include_owner else (rankings, peak)

    def candidates(self, probes, roster=None):
        # Policy only consumes the winner and runner-up for its margin check.
        return self.rank_batch(probes, roster, limit=2)

    def best_match(self, probe_embedding, top_k=3, roster=None):
        return self.rank_batch([probe_embedding], roster, top_k)[0]

    def get_student(self, roll: str, name: str) -> Optional[list]:
        """Get student embeddings list."""
        key = f"{roll}_{name}" if roll else name
        return self.data.get(key)
    
    def get_all_students(self) -> Dict[str, list]:
        """
        Get all enrolled students dictionary.
        
        Returns:
            Dictionary mapping student keys to list of embeddings
        """
        return self.data.copy()
    
    def delete_student(self, roll: str, name: str) -> bool:
        """Delete student from database."""
        key = f"{roll}_{name}" if roll else name
        if key in self.data:
            del self.data[key]
            logger.debug("Gallery membership changed")
            return True
        return False
    
    def get_student_count(self) -> int:
        """Get total number of enrolled students."""
        return len(self.data)
    
    def search_by_key(self, key: str) -> Optional[list]:
        """Search student embeddings by full key."""
        return self.data.get(key)
    
    def remove_student(self, student_key: str) -> bool:
        """Remove student using full key."""
        if student_key in self.data:
            del self.data[student_key]
            logger.debug("Gallery membership changed")
            return True
        return False

    def clear(self):
        """Clear all student records from database."""
        self.data.clear()
        self.save_database()
        logger.debug("Gallery cleared")


