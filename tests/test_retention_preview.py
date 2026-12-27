"""Use disposable evidence only. No real register or photos."""
from datetime import datetime, timedelta
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from core.history import History
from core.retention import PreviewChanged


class RetentionTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "reports"
        (self.folder / "scores").mkdir(parents=True)
        self.history = History(self.folder)
        self.old = (datetime.now()-timedelta(days=16)).isoformat()
        with self.history.connect() as db:
            for key, stamp in (("old", self.old), ("recent", datetime.now().isoformat())):
                db.execute("INSERT INTO lectures(id,recorded) VALUES(?,?)", (key, stamp))
                db.execute("INSERT INTO observations(lecture,student) VALUES(?,?)", (key, "test"))
                db.execute("INSERT INTO camera_views(lecture,position,faces) VALUES(?,1,?)", (key, b"faces"))
                db.execute("INSERT INTO local_photos VALUES(?,1,?)", (key, b"picture"))
                db.execute("INSERT INTO review_places VALUES(?,?)", (key, b"place"))
                db.execute("INSERT INTO drafts VALUES(?,?,?)", (key, stamp, b"draft"))
                db.execute("INSERT INTO draft_views VALUES(?,1,1,?,?)", (key, b"details", b"picture"))

    def test_database_only_cleanup(self):
        with patch("core.history.decode", side_effect=AssertionError):
            plan = self.history.retention_preview()
            self.assertTrue(plan.has_items)
            self.assertEqual([n for _, n in plan.counts], [0, 0, 1, 1, 1, 1])
            self.assertEqual(self.history.purge(confirmed=plan), (0, []))
        self.assertFalse(self.history.retention_preview().has_items)
        with self.history.connect() as db:
            for table in ("draft_views", "drafts", "local_photos", "review_places"):
                self.assertEqual(db.execute(f"SELECT * FROM {table}").fetchone()[0], "recent")
                self.assertEqual(db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM observations").fetchone()[0], 2)
            self.assertEqual(db.execute("SELECT lecture FROM camera_views WHERE faces IS NOT NULL").fetchall(),
                             [("recent",)])

    def test_changed_file_cancels_database_and_file_cleanup(self):
        doc = self.folder / "old.docx"
        doc.touch()
        plan = self.history.retention_preview()
        doc.write_bytes(b"new content")
        with self.assertRaises(PreviewChanged):
            self.history.purge(confirmed=plan)
        self.assertTrue(doc.exists())
        self.assertEqual(len(self.history.retention_preview().photos), 1)

    def test_swapped_review_place_with_same_count_is_stale(self):
        plan = self.history.retention_preview()
        with self.history.connect() as db:
            db.execute("DELETE FROM review_places WHERE lecture='old'")
            db.execute("INSERT INTO lectures(id,recorded) VALUES('other',?)", (self.old,))
            db.execute("INSERT INTO review_places VALUES('other',?)", (b"place",))
        with self.assertRaises(PreviewChanged):
            self.history.purge(confirmed=plan)
        self.assertEqual(len(self.history.retention_preview().drafts), 1)

    def test_fixed_cutoff_does_not_sweep_later_expirations(self):
        plan = self.history.retention_preview()
        with self.history.connect() as db:
            db.execute("UPDATE lectures SET recorded=? WHERE id='recent'", (plan.cutoff,))
        self.history.purge(confirmed=plan)
        self.assertEqual(self.history.retention_preview().photos, (("recent", 1),))

    def test_auto_cleanup_limits_and_retry(self):
        doc = self.folder / "old.docx"
        score = self.folder / "scores" / "old.csv"
        keep = [self.folder / name for name in ("old.txt", "recent.docx", "other.docx", "old.csv")]
        for path in [doc, score, *keep]:
            path.touch()
        self.assertEqual(set(self.history.expired()), {doc, score})
        with patch.object(Path, "unlink", side_effect=PermissionError):
            removed, failed = self.history.purge()
        self.assertEqual(removed, 0)
        self.assertCountEqual(failed, ["old.docx", "old.csv"])
        self.assertEqual(self.history.purge(), (2, []))
        self.assertTrue(all(p.exists() for p in keep))
