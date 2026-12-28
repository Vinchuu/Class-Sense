"""Time draft recovery and verify exported identities on synthetic two-division rosters."""
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch
import sys
import csv
import cv2
import numpy as np
from docx import Document

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"src"))
from core.attendance import Capture, Detection, Lecture, Policy
from core.registry import Student, Registry
from core.history import History
from report_generator import ReportGenerator


def check(size):
    with TemporaryDirectory() as folder:
        root = Path(folder)
        directory = root/"reports"
        registry = Registry(root/"students.sqlite")
        registry.register([Student.create(f"{i%100+1:03}", f"Demo {i%100+1}", "AB"[i//100])
                           for i in range(size)])
        labels = {key:s.label for key,s in registry.students().items()}
        keys = tuple(labels)
        history = History(directory)
        lecture = Lecture("Demo",keys,Policy(),"09:00",labels=labels)
        image = cv2.imencode(".jpg",np.zeros((480,640,3),np.uint8))[1].tobytes()
        for point in range(6):
            matches = [Detection((10,10,65,65),key,.85,"strong") for key in keys[:-1]]
            view = Capture(f"09:{point*10:02}",matches,image,1,point+1)
            history.checkpoint(lecture,[view],[])
        start = perf_counter()
        recovered = History(directory).recover(lecture.draft_id, release_images=True)
        assert all(view.image is None for view in recovered.captures)
        loaded = perf_counter()
        with patch("report_generator.REPORTS_DIR",directory):
            doc, text = ReportGenerator().lecture_report(recovered,"10:00")
        saved = perf_counter()
        assert sum(view.image is not None for view in recovered.captures) == 2
        assert all(view.image_bytes() == image for view in recovered.captures)
        assert not history.unfinished()
        assert len(history.month(lecture.day[:7])) == size
        document = Document(doc)
        assert len(document.inline_shapes) == 2
        assert len(history.views(Path(doc).stem)) == 6
        cells = document.tables[0].rows
        assert len(cells) == size+1
        assert [row.cells[0].text for row in list(cells)[1:]] == list(labels.values())
        assert cells[-1].cells[2].text == "Not detected"
        assert cells[1].cells[2].text == "Present"
        scores = next((directory/"scores").glob("*.csv"))
        with scores.open(encoding="utf-8-sig") as stream:
            assert {r["candidate"] for r in csv.DictReader(stream)} == set(list(labels.values())[:-1])
        output = Path(text).read_text(encoding="utf-8-sig") + "\n".join(p.text for p in document.paragraphs)
        assert all(label in output for label in labels.values())
        assert not any(key in output for key in keys)
        print(f"{size:3} students   recovery {loaded-start:.3f}s   export and save {saved-loaded:.3f}s   passed",
              flush=True)


if __name__ == "__main__":
    for size in (90,100,150,200):
        check(size)
