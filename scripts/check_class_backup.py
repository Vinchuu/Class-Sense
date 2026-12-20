"""Exercise 200 profiles without real faces, installed settings or email."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import perf_counter
import cv2
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from core.terms import Terms
from core.registry import Student
from core.diagnostics import check_register
from core.register_backup import save_backup, restore_backup


def check():
    with TemporaryDirectory() as work:
        terms = Terms(Path(work))
        registry = terms.active()
        rng = np.random.default_rng(116)
        # Geometry and JPEG size are synthetic. This test measures storage and integrity.
        pictures = [cv2.imencode(".jpg",rng.integers(0,256,(108,108,3),dtype=np.uint8))[1].tobytes()
                    for _ in range(5)]
        for i in range(200):
            student = Student.create(f"{i%100+1:03}",f"Practice {i}","AB"[i//100])
            registry.enroll(student,[(pic,rng.normal(size=512)) for pic in pictures])
        keys = list(registry.students())
        start = perf_counter()
        backup = save_backup(registry)
        elapsed = perf_counter()-start
        assert backup.stat().st_size>2*1024*1024
        registry.recycle(keys[0])
        registry.edit(registry.student(keys[1]),"002","Updated","C")
        start = perf_counter()
        safety = restore_backup(registry,backup)
        restored = perf_counter()-start
        total,ready,checks = check_register(registry)
        assert (total,ready,sum(checks.values()))==(200,200,0),checks
        assert not registry.removed() and list(registry.students())==keys
        assert registry.reference(keys[0])==pictures[0]
        restore_backup(registry,safety)
        assert len(registry.students())==199 and registry.student(keys[1]).name=="Updated"
        assert registry.removed()[0][0] == keys[0]
        registry.recover_student(keys[0])
        assert registry.reference(keys[0])==pictures[0]
        print(f"200 students, 1000 photos, {backup.stat().st_size/1024**2:.2f} MiB, "
              f"save {elapsed:.2f}s, restore including safety snapshot {restored:.2f}s, undo verified")


if __name__=="__main__":
    check()
