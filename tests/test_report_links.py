"""Check the saved OOXML targets, including recovered and ambiguous views."""
from io import BytesIO
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from docx import Document
from docx.oxml.ns import qn
from docx.shared import Inches
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from core.attendance import Capture, Detection, Lecture, Policy
from core.history import History
from core.report_links import representative_faces
from report_generator import ReportGenerator


class ReportLinksTest(unittest.TestCase):
    def setUp(self):
        picture = BytesIO()
        Image.new("RGB", (50, 50), "green").save(picture, "JPEG")
        first = [Detection((), "A", .49, "review"), Detection((), "B", .48, "review")]
        second = [Detection((), None, .02, "unknown"), Detection((), "A", .8, "strong")]
        self.views = [Capture("09:00", faces, picture.getvalue(), i, 1)
                      for i, faces in enumerate((first, second), 1)]

    def test_best_candidate_and_camera_local_face_numbers(self):
        self.assertEqual(representative_faces(self.views), {"A": (2, 2), "B": (1, 2)})
        self.views[0].detections[0].decision = "probable"
        self.views[1].detections[1].spoof = .98
        self.assertEqual(representative_faces(self.views)["A"], (1, 1))

    def test_tall_photo_fits_inside_page(self):
        photo = BytesIO()
        Image.new("RGB", (100, 400), "green").save(photo, "JPEG")
        self.views[0].image = photo.getvalue()
        with TemporaryDirectory() as folder:
            lecture = Lecture("Demo", ("A", "B"), Policy(), "09:00", captures=self.views)
            with patch("report_generator.REPORTS_DIR", Path(folder) / "reports"):
                path, _ = ReportGenerator().lecture_report(lecture, "09:00")
            picture = Document(path).inline_shapes[0]
            self.assertEqual((picture.width, picture.height), (Inches(1.5), Inches(6)))

    def test_word_bookmarks_are_internal_and_resolve(self):
        with TemporaryDirectory() as folder:
            directory = Path(folder) / "reports"
            history = History(directory)
            lecture = Lecture("Demo", ("A", "B", "C"), Policy(), "09:00")
            history.checkpoint(lecture, self.views, [])
            recovered = history.recover(lecture.draft_id)
            with patch("report_generator.REPORTS_DIR", directory):
                path, text = ReportGenerator().lecture_report(recovered, "09:00")
            doc = Document(path)
            self.assertEqual(len(doc.inline_shapes), 2)
            targets = [n.get(qn("w:name")) for n in doc._element.xpath("//w:bookmarkStart")]
            self.assertEqual(targets, ["Roster", "Photo_1", "Photo_2"])
            links = doc._element.xpath("//w:hyperlink")
            self.assertEqual([e.get(qn("w:anchor")) for e in links],
                             ["Photo_2", "Photo_1", "Photo_1", "Roster", "Roster"])
            self.assertFalse(any(e.get(qn("r:id")) for e in links))
            self.assertEqual([e.find(".//" + qn("w:t")).text
                              for e in links[:3]], ["2 / 2", "1 / 2", "Browse"])
            report = Path(text).read_text(encoding="utf8")
            self.assertIn("Photo 2, face 2", report)
            self.assertNotIn("0.49", report)
