"""Offline audit cases. No network, camera or user records."""
from datetime import datetime
from io import BytesIO
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch
from zipfile import ZipFile

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from core.attendance import Capture, Lecture, Policy
from core.database import FaceDatabase
from core.history import History
from core.inputs import filename_part, csv_safe, load_image
from core.protection import PREFIX, decode_setting
from core.registry import Registry, Student
from core.register_backup import prune
from email_automation import EmailAutomation
from settings_manager import SettingsManager
from tabs.insights import picture


class AuditTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_legacy_is_never_unpickled(self):
        path = self.root / "faces.pkl"
        path.write_bytes(b"legacy")
        with patch("pickle.load", side_effect=AssertionError):
            db = FaceDatabase(path)
            db.data = {"A": [np.ones(512, dtype=np.float32)]}
            db.save_database()
            self.assertTrue(db.store.read_bytes().startswith(PREFIX))
            np.testing.assert_array_equal(FaceDatabase(path).data["A"], db.data["A"])
        self.assertEqual(path.read_bytes(), b"legacy")

    def test_windows_names_and_csv(self):
        for value in ("CON", "NUL.txt", "Lpt1", "x.", "A/B", "D:1", "a\nb", "x"*91):
            with self.assertRaises(ValueError):
                filename_part(value)
        self.assertEqual(filename_part("DBMS (A)"), "DBMS (A)")
        for field in ("=test", " +1", "-2", "@name", "\t123"):
            self.assertEqual(csv_safe(field), "'" + field)
        self.assertEqual(csv_safe("01"), "01")

    def test_invalid_term_writes_nothing(self):
        from report_generator import ReportGenerator
        lecture = Lecture("DBMS", ("A",), Policy(), "09:00", [Capture("09:01", [], b"x")], term="2026/27:S1")
        with patch("report_generator.REPORTS_DIR", self.root), self.assertRaises(ValueError):
            ReportGenerator().lecture_report(lecture, "10:00")
        self.assertFalse(list(self.root.iterdir()))

    def test_save_reads_only_transaction_connection(self):
        history = History(self.root / "reports")
        view = Capture("09:00", [], b"jpeg", 1, 1)
        lecture = Lecture("Trial", ("A",), Policy(), "09:00", [view])
        history.checkpoint(lecture, [view], [], release_images=True)
        with patch("core.history.sqlite3.connect", wraps=sqlite3.connect) as opened:
            history.save("trial", lecture, "10:00", datetime.now(), {1: 1})
            self.assertEqual(opened.call_count, 1)
        self.assertEqual(view.image, b"jpeg")

    @patch("email_automation.smtplib.SMTP")
    def test_smtp_validation_attachment_and_cleanup(self, smtp):
        mail = EmailAutomation({"sender_email": "teacher@example.org", "sender_password": "secret",
                                "email_enabled": True})
        path = self.root / "Lab notes 01.txt"
        path.write_text("demo")
        for addr in ("", "no@domain", "bad@.org", "a@b.org\r\nCc: other@example.org"):
            self.assertFalse(mail.send_attendance_report("Lab", [path], addr))
        smtp.assert_not_called()
        server = smtp.return_value.__enter__.return_value
        server.send_message.return_value = {}
        self.assertTrue(mail.send_attendance_report("Lab", [path], "a@example.org"))
        msg = server.send_message.call_args.args[0]
        self.assertEqual(next(msg.iter_attachments()).get_filename(), path.name)
        server.login.side_effect = OSError("offline")
        self.assertFalse(mail.test_email_connection())
        self.assertEqual(smtp.return_value.__exit__.call_count, 2)

    def test_picture_bounds_and_xml(self):
        file = self.root / "fixture.png"
        Image.new("RGB", (20, 20)).save(file)
        self.assertEqual(load_image(file).shape, (20, 20, 3))
        for key in ("MAX_PIXELS", "MAX_BYTES"):
            with patch("core.inputs." + key, 10), self.assertRaises(ValueError):
                load_image(file)
        with ZipFile(self.root / "report.docx", "w") as doc:
            doc.writestr("word/_rels/document.xml.rels", "<!DOCTYPE root><root/>")
        with self.assertRaisesRegex(ValueError, "Document type"):
            picture(self.root / "report.docx", 1)

    def test_current_label_wins_over_alphabetical_max(self):
        history = History(self.root / "reports")
        for number, label in enumerate(("Z old", "A current"), 1):
            lec = Lecture("DBMS", ("key",), Policy(), "09:00",
                          labels={"key": label}, day=f"2026-10-0{number}")
            history.save(str(number), lec, "10:00", datetime.now())
        self.assertEqual(history.month("2026-10")[0][2:4], ("A current", 2))

    def test_legacy_nullable_schema_and_roster_rollback(self):
        path = self.root / "students.sqlite"
        db = sqlite3.connect(path)
        db.execute("CREATE TABLE students(student_id TEXT PRIMARY KEY,roll TEXT,name TEXT,division TEXT)")
        db.close()
        reg = Registry(path)
        with reg.connect() as db, self.assertRaises(sqlite3.IntegrityError):
            db.execute("INSERT INTO students VALUES('x',NULL,'Name','A')")
        student = Student.create("01", "Example", "A")
        reg.register([student])
        reg.roster_path.write_text("[")
        with self.assertRaisesRegex(ValueError, "lecture_rosters"):
            reg.edit(student, "02", "Example", "A")
        self.assertEqual(reg.student(student.student_id).roll, "01")

    def test_settings_unicode_and_failure_rollback(self):
        path = self.root / "settings.json"
        with patch("settings_manager.SETTINGS_FILE", path):
            sm = SettingsManager()
            sm.update({"sources":"0", "subject":"गणित"})
            self.assertEqual(SettingsManager().get("subject"), "गणित")
            original = path.read_bytes()
            with patch.object(Path, "replace", side_effect=PermissionError), self.assertRaises(PermissionError):
                sm.update({"subject":"different"})
            self.assertEqual(original, path.read_bytes())
            self.assertEqual(list(self.root.iterdir()), [path])
        with self.assertRaises(ValueError):
            decode_setting(1)

    def test_manual_backup_churn_keeps_safety_snapshot(self):
        folder = self.root / "register_backups"
        folder.mkdir()
        day = datetime.now().date().isoformat()
        safety = folder / (day + "_00_safety.csreg")
        safety.touch()
        for i in range(10):
            (folder / f"{day}_{i:02}_manual.csreg").touch()
        prune(SimpleNamespace(path=self.root / "students.sqlite"))
        self.assertTrue(safety.exists())
        self.assertEqual(len(list(folder.glob("*manual.csreg"))), 7)

    def test_subject_names_and_invalid_camera(self):
        from tabs.settings_tab import SettingsTab
        from tabs.enrollment_tab import EnrollmentTab
        form = Mock(current_subjects={"DBMS": ""})
        form.new_email_entry.get.return_value = ""
        with patch("tabs.settings_tab.messagebox.showwarning") as warning:
            for value in ("dbms", "NUL", "Lab:1", "C++"):
                form.new_sub_entry.get.return_value = value
                SettingsTab.add_subject(form)
            self.assertEqual(warning.call_count, 3)
            self.assertEqual(set(form.current_subjects), {"C++", "DBMS"})
        form.camera_active = False
        form.app.settings_manager.get.return_value = "bad-source"
        with patch("tabs.enrollment_tab.parse_sources", side_effect=ValueError("Invalid camera")):
            EnrollmentTab.toggle_camera(form)
        form.hint.configure.assert_called_once_with(text="Invalid camera")

    def test_missing_reference_restores_modal(self):
        from tabs.live_capture_tab import LiveCaptureTab
        tab, parent, lecture = Mock(), Mock(), Mock()
        engine = tab.app.face_recognition
        engine.suggestions.return_value = [("A", Mock(), Mock())]
        engine.registry.reference.return_value = None
        with patch("tabs.live_capture_tab.ctk") as widgets, patch("tabs.live_capture_tab.messagebox") as dialogs:
            LiveCaptureTab.review_updates(tab, parent, lecture)
            widgets.CTkToplevel.return_value.destroy.assert_called_once()
            dialogs.showerror.assert_called_once()
            parent.grab_set.assert_called_once()
            engine.registry.approve.assert_not_called()

    def test_snapshot_during_refresh(self):
        from concurrent.futures import ThreadPoolExecutor
        from face_recognition_module import FaceRecognitionModule
        engine = FaceRecognitionModule.__new__(FaceRecognitionModule)
        engine.legacy, engine.db = {}, SimpleNamespace()
        class RegistryStub:
            counter = 0

            def gallery(self):
                self.counter += 1
                return {self.counter: ()}, {self.counter: ()}

            def students(self):
                return {self.counter: SimpleNamespace(label="Name")}

        engine.registry = RegistryStub()
        engine.refresh_gallery()

        def work(i):
            if i % 2:
                engine.refresh_gallery()
            original, recent, labels = engine.gallery_snapshot()
            self.assertEqual(original.keys(), recent.keys())
            self.assertEqual(original.keys(), labels.keys())

        with ThreadPoolExecutor(4) as pool:
            list(pool.map(work, range(1000)))

    def test_backup_disappears_before_render(self):
        from tabs.register_tools import RegisterTools
        form = Mock()
        with patch("tabs.register_tools.snapshots", return_value=[self.root / "gone.csreg"]), \
                patch("tabs.register_tools.ctk.CTkButton"):
            RegisterTools.backups(form)
        form.table.assert_not_called()
        self.assertIn("changed", form.note.call_args.args[0])

    def test_busy_closures_show_reason(self):
        from tabs.register_tools import RegisterTools
        from tabs.draft_review import DraftReview
        for action in (RegisterTools.close, DraftReview.cancel):
            dialog = Mock(busy=True, locked=True)
            action(dialog)
            dialog.destroy.assert_not_called()
            label = dialog.status if action is RegisterTools.close else dialog.result
            label.configure.assert_called_once_with(text="Wait for the current task to finish.")

    def test_config_has_no_repeated_defaults_and_respects_mail_switch(self):
        import ast
        import config
        tree = ast.parse(Path(config.__file__).read_text(encoding="utf8"))
        names = [target.id for item in tree.body if isinstance(item, ast.Assign)
                 for target in item.targets if isinstance(target, ast.Name)]
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(config.EMOTION_CONFIDENCE_THRESHOLD, 0.6)
        for name in config.__all__:
            self.assertTrue(hasattr(config, name), name)
        with patch("settings_manager.SETTINGS_FILE", self.root / "settings.json"):
            settings = SettingsManager()
            settings.update({"email_enabled": True, "sender_email": "teacher@example.org",
                             "sender_password": "example"})
            self.assertTrue(config.is_email_configured())
            settings.update({"email_enabled": False})
            self.assertFalse(config.is_email_configured())

    def test_first_duplicate_survives_multiple_rejections(self):
        from tabs.enrollment_tab import EnrollmentTab
        from core.registry import DuplicateFace
        from concurrent.futures import Future

        def submit(job):
            result = Future()
            result.set_result(job())
            return result

        tab = Mock(samples=[], quality=[], crops=[], pending=None, controls=[Mock() for _ in range(6)])
        tab.needs_choice.return_value = False
        tab.worker.submit.side_effect = submit
        tab.app.settings_manager.get.return_value = {}
        tab.app.face_recognition.enrollment_vector.side_effect = [(1, (), "a"), (2, (), "b")]
        errors = [DuplicateFace("one", "duplicate"), DuplicateFace("two", "duplicate")]
        with patch("tabs.enrollment_tab.validate_sample", side_effect=errors):
            EnrollmentTab.validate(tab, [1, 2])
        self.assertEqual(tab.comparison, ("one", "a", 1))
        self.assertEqual(tab.samples, [])

    def test_zero_fps_is_distinct_from_missing(self):
        from tabs import insights
        rows = [dict(position=i, camera=1, point=i, fps=value) for i, value in enumerate((0.0, None))]
        with patch.multiple(insights, ctk=Mock(), note=Mock(), quiet=Mock(), keyboard_target=Mock()), \
                patch.object(insights, "table") as table:
            insights.Insights.health(Mock(views=rows))
            calls = table.return_value.insert.call_args_list
            self.assertEqual([call.kwargs["values"][3] for call in calls], [0.0, "-"])

    def test_retention_mixed_clocks_without_rewriting_old_records(self):
        from datetime import timezone, timedelta
        from core.history import utc_stamp
        history = History(self.root / "reports")
        now = datetime.now(timezone.utc)
        edge = now - timedelta(days=15)
        stamps = {"old": (edge - timedelta(hours=1)).astimezone(timezone(timedelta(hours=8))).isoformat(),
                  "new": (edge + timedelta(hours=1)).astimezone(timezone(timedelta(hours=-7))).isoformat(),
                  "legacy": datetime.now().isoformat(), "bad": "invalid"}
        with history.connect() as db:
            for key, value in stamps.items():
                db.execute("INSERT INTO lectures(id,recorded) VALUES(?,?)", (key,value))
                db.execute("INSERT INTO review_places VALUES(?,?)", (key,b"x"))
        self.assertEqual(history.retention_preview().places, (("old",),))
        history.purge()
        with history.connect() as db:
            self.assertEqual(dict(db.execute("SELECT id,recorded FROM lectures")), stamps)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM review_places").fetchone()[0], 3)
        self.assertEqual(utc_stamp(now), utc_stamp(now.astimezone()))

    def test_camera_scheme_warnings_and_health(self):
        from core.cameras import parse_sources, plaintext_streams, Camera
        from threading import Lock
        self.assertFalse(plaintext_streams(parse_sources("0\nhttps://example.invalid\nrtsps://example.invalid")))
        for scheme in ("rtsp", "HTTP"):
            self.assertTrue(plaintext_streams(parse_sources(scheme + "://example.invalid/live")))
        with self.assertRaises(ValueError):
            parse_sources("999999999999")
        camera = Camera.__new__(Camera)
        camera.fps, camera.retries, camera.lock = 0.0, 0, Lock()
        self.assertEqual(camera.health()["fps"], 0.0)
