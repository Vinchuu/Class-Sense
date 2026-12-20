"""Re-extract protected vectors after checking every original photograph."""
import sys
from pathlib import Path
import cv2
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from face_recognition_module import FaceRecognitionModule
from core.registry import unit


def main():
    engine = FaceRecognitionModule()
    with engine.registry.connect() as db:
        references = db.execute("SELECT student_id,position,image FROM originals").fetchall()
        for student_id, position, image in references:
            frame = cv2.imdecode(np.frombuffer(engine.registry.decode(image), np.uint8), cv2.IMREAD_COLOR)
            faces = engine.detect_and_filter(frame)
            if len(faces) != 1:
                raise ValueError(f"Check {student_id} image {position}. No changes saved.")
            vector = engine.registry.encode(unit(faces[0].embedding).tobytes())
            db.execute("UPDATE originals SET vector=? WHERE student_id=? AND position=?", (vector, student_id, position))
    print(f"Refreshed {len(references)} vectors.")


if __name__ == "__main__":
    main()
