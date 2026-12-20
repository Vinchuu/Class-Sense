"""Check model reuse without opening a camera or accessing external services."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))


def test_model_reuse():
    import numpy as np
    from face_recognition_module import FaceRecognitionModule
    from core.attendance import Lecture, Policy
    engine = FaceRecognitionModule()
    original = engine.app
    session = Lecture("TEST", ("test",), Policy(), "09:00")
    for _ in range(2):
        engine.observe(np.zeros((480, 640, 3), np.uint8), session, "09:00")
        assert engine.app is original


if __name__ == "__main__":
    test_model_reuse()
    print("Same model instance used throughout.")
