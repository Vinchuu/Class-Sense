"""Report file discovery and change detection with disposable exports."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from tabs.reports_tab import exports


class ReportExportTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def test_discovery_excludes_lock_files_folders_and_unrelated_data(self):
        for name in ("~$lecture.docx", "history.db", "notes.txt.bak", "a.CSV", "b.Docx", "c.txt"):
            (self.folder / name).touch()
        (self.folder / "archive.docx").mkdir()
        self.assertEqual({item.path.name for item in exports(self.folder)}, {"a.CSV", "b.Docx", "c.txt"})

    def test_replaced_deleted_or_modified_export_is_stale(self):
        path = self.folder / "lecture.txt"
        path.write_text("first")
        original, = exports(self.folder)
        self.assertTrue(original.unchanged())
        path.write_text("longer report")
        self.assertFalse(original.unchanged())
        revised, = exports(self.folder)
        path.unlink()
        self.assertFalse(revised.unchanged())
        path.mkdir()
        self.assertFalse(revised.unchanged())
