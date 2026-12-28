"""Read-only checks. Return aggregated counts without exposing face data or names."""
import json
import cv2
import pywintypes
import numpy as np
from core.protection import PREFIX, unprotect


def check_register(registry,history=None,legacy=()):
    counts = {}
    with registry.connect() as db:
        db.execute("BEGIN")
        counts["SQLite register errors"] = sum(r!=("ok",) for r in db.execute("PRAGMA integrity_check"))
        counts["Broken register links"] = sum(1 for _ in db.execute("PRAGMA foreign_key_check"))
        profiles = db.execute("""SELECT s.student_id,count(o.position) FROM students s
            LEFT JOIN originals o USING(student_id) GROUP BY s.student_id""").fetchall()
        enrolled = {key for key,n in profiles if n==5}
        counts["Incomplete photo sets"] = sum(n not in (0,5) for key,n in profiles)
        counts["Updates without five references"] = sum(key not in enrolled for key, in
            db.execute("SELECT DISTINCT student_id FROM adaptations"))
        bad_images = bad_vectors = 0
        for image, in db.execute("SELECT image FROM originals"):
            try:
                if not isinstance(image, bytes) or not image.startswith(PREFIX) or cv2.imdecode(np.frombuffer(unprotect(image),np.uint8),1) is None:
                    bad_images += 1
            except (ValueError, TypeError, cv2.error, pywintypes.error):
                bad_images += 1
        for blob, in db.execute("SELECT vector FROM originals UNION ALL SELECT vector FROM adaptations"):
            try:
                if not isinstance(blob, bytes) or not blob.startswith(PREFIX):
                    raise ValueError("Unprotected vector.")
                vector = np.frombuffer(unprotect(blob),np.float32)
                if vector.shape!=(512,) or not np.isclose(np.linalg.norm(vector),1,atol=.001):
                    bad_vectors += 1
            except (ValueError, TypeError, cv2.error, pywintypes.error):
                bad_vectors += 1
        counts["Unreadable photos"] = bad_images
        counts["Invalid embeddings"] = bad_vectors
        flagged = {s for s, in db.execute("SELECT subject FROM review_rosters")}
    if registry.roster_path.exists():
        try:
            rosters = json.loads(registry.roster_path.read_text(encoding="utf8"))
            if not isinstance(rosters,dict):
                raise ValueError()
            valid = enrolled | set(legacy)
            counts["Rosters needing review"] = sum(
                subject in flagged or not isinstance(keys,list) or not keys or
                len(set(keys)) != len(keys) or not set(keys)<=valid for subject,keys in rosters.items())
        except (ValueError,OSError,TypeError):
            counts["Unreadable roster file"] = 1
    if history is not None:
        with history.connect() as db:
            counts["SQLite lecture history errors"] = sum(r!=("ok",) for r in db.execute("PRAGMA integrity_check"))
            counts["Broken lecture links"] = sum(1 for _ in db.execute("PRAGMA foreign_key_check"))
    return len(profiles),len(enrolled),counts
