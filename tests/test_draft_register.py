"""Day 3 register regression checks on synthetic records."""
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
from io import BytesIO
from PIL import Image
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from core.attendance import Lecture, Policy, Capture
from core.history import History


class DraftRegisterTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.history = History(Path(tmp.name) / "reports")

    def draft(self, start="09:00"):
        lecture = Lecture("Networks", ("a", "b"), Policy(), start, term="SE A")
        for i, stamp in enumerate(("09:00", "09:10"), 1):
            views = [Capture(stamp, [], b"fake image", camera, i) for camera in (1, 2)]
            self.history.checkpoint(lecture, views, [])
        return lecture.draft_id

    def test_summary_does_not_decode_images(self):
        key = self.draft()
        from core.history import decode
        with patch("core.history.decode", wraps=decode) as decoder:
            row, = self.history.draft_summaries()
            self.assertEqual(decoder.call_count, 2)
        self.assertEqual(row["key"], key)
        self.assertEqual((row["term"], row["size"], row["points"], row["views"], row["last"]),
                         ("SE A", 2, 2, 4, "09:10"))
        self.assertNotIn("roster", row)
        self.assertNotIn("labels", row)

    def test_unreadable_and_expired_drafts(self):
        good, damaged, old = self.draft(), self.draft(), self.draft()
        with self.history.connect() as db:
            db.execute("UPDATE drafts SET header=? WHERE id=?", (b"damaged", damaged))
            db.execute("UPDATE drafts SET created=? WHERE id=?",
                       ((datetime.now()-timedelta(days=16)).isoformat(), old))
        self.assertEqual({r["key"]:r["readable"] for r in self.history.draft_summaries()},
                         {good:True, damaged:False})

    def test_review_filter_before_pagination_and_stable_ties(self):
        with self.history.connect() as db:
            for i in range(32):
                key = f"{i:02}"
                db.execute("INSERT INTO lectures VALUES(?,?,?,?,?,?,?)",
                           (key, "2026-12-10", "Networks", "10:00", "11:00", 6, "same"))
                if i == 31:
                    continue
                db.execute("INSERT INTO observations VALUES(?,?,?,?,?)", (key,"a","A","Present",3))
                if i % 2 == 0:
                    db.execute("INSERT INTO observations VALUES(?,?,?,?,?)", (key,"b","B","Review",0))
        first = self.history.find_lectures("net", True)
        second = self.history.find_lectures("net", True, 12)
        self.assertEqual(len(first), 13)
        self.assertEqual(first[12], second[0])
        self.assertEqual([r[-1] for r in first[:12]+second], [f"{i:02}" for i in range(30,-1,-2)])
        self.assertTrue(all(r[4:7] == (1, 1, 0) for r in first+second))
        self.assertEqual(self.history.find_lectures()[0][-1], "30")

    def test_combined_search_and_status_filters(self):
        with self.history.connect() as db:
            for i, status in enumerate(("Present", "Review", "Not detected")):
                key = str(i)
                db.execute("INSERT INTO lectures VALUES(?,?,?,?,?,?,?)",
                           (key, "2026-10-01", "DBMS", "09:00:10", "10:00:10", 6, "same"))
                db.execute("INSERT INTO lecture_terms VALUES(?,?)", (key, "S2"))
                db.execute("INSERT INTO observations VALUES(?,?,?,?,?)", (key, "A", "One", "Present", 4))
                db.execute("INSERT INTO observations VALUES(?,?,?,?,?)", (key, "B", "Two", status, 0))
        for i, status in enumerate(("All present", "Review", "Not detected")):
            rows = self.history.find_lectures("s2 09:00 dbMS 2026-10", status=status, show_finish=True)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0][-1], str(i))
            self.assertEqual(rows[0][2], "10:00:10")
        self.assertEqual(len(self.history.find_lectures("10:00", status="Needs review")), 2)
        self.assertFalse(self.history.find_lectures("DBMS 11:00"))
        self.assertFalse(self.history.find_lectures("% _"))

    def test_changed_draft_skips_decode_and_keeps_every_view(self):
        key = self.draft()
        with patch("core.history.decode", side_effect=AssertionError("Stale draft decrypted")):
            with self.assertRaisesRegex(ValueError, "draft changed"):
                self.history.recover(key, expected_views=3, release_images=True)
        self.assertEqual(self.history.draft_summaries()[0]["views"], 4)

    def test_invalid_metrics_do_not_publish_a_partial_lecture(self):
        from core.history import protected_json
        key = self.draft()
        with self.history.connect() as db:
            db.execute("UPDATE draft_views SET details=? WHERE draft=? AND camera=2",
                       (protected_json(["09:00", [], [], "broken"]), key))
        with self.assertRaisesRegex(ValueError, "checkpoint 1, camera 2"):
            self.history.recover(key)
        self.assertEqual(self.history.unfinished_count(), 1)

    def test_damaged_photo_keeps_draft(self):
        key = self.draft()
        with self.assertRaisesRegex(ValueError, "checkpoint 1, camera 1"):
            self.history.check_draft(key, 4)
        self.assertEqual(self.history.unfinished_count(), 1)
        self.assertFalse(self.history.sessions())

    def test_partial_check_and_changed_view_count(self):
        lecture = Lecture("Systems", ("a",), Policy(), "09:00")
        image = BytesIO()
        Image.new("RGB", (8, 8), "green").save(image, "JPEG")
        for point in (1, 3):
            self.history.checkpoint(lecture, [Capture("09:10", [], image.getvalue(), 1, point)],
                                    [2] if point == 3 else [])
        key = lecture.draft_id
        self.assertEqual(self.history.check_draft(key, 2), (2, 1, 1))
        with self.assertRaisesRegex(ValueError, "draft changed"):
            self.history.recover(key, verify_images=True, expected_views=1)
        self.assertEqual(self.history.unfinished_count(), 1)
        with self.history.connect() as db:
            db.execute("UPDATE drafts SET created=?", ((datetime.now()-timedelta(days=16)).isoformat(),))
        self.assertEqual(self.history.unfinished_count(), 0)
        with self.assertRaisesRegex(ValueError, "expired"):
            self.history.check_draft(key, 2)

    def test_direct_lecture_lookup_and_latest(self):
        self.assertIsNone(self.history.session())
        with self.history.connect() as db:
            for i in range(2):
                db.execute("INSERT INTO lectures VALUES(?,?,?,?,?,?,?)",
                           (str(i), "2026-10-01", "DBMS", "09:00", "10:00", 6, str(i)))
            db.execute("INSERT INTO lecture_terms VALUES(?,?)", ("0", "S2"))
        self.assertEqual(self.history.session()[0], "1")
        self.assertEqual(self.history.session("0")[3], "DBMS · S2")
        self.assertIsNone(self.history.session("missing"))
