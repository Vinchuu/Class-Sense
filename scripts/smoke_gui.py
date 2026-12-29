"""Windows GUI smoke test with temporary data, simulated cameras and no email."""
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch
import cv2
import numpy as np
from skimage import data

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import config
import main
import report_generator
import settings_manager
from tabs import reports_tab
from core.registry import unit
from core.attendance import Lecture, Policy


def smoke(root):
    config.DATA_DIR = root
    config.ENCODINGS_FILE = root / "empty.pkl"
    main.REPORTS_DIR = report_generator.REPORTS_DIR = reports_tab.REPORTS_DIR = root / "reports"
    main.REPORTS_DIR.mkdir()
    settings_manager.SETTINGS_FILE = root / "settings.json"
    app = main.AttendanceApp()
    app.withdraw()
    errors = []
    app.report_callback_exception = lambda cls, value, tb: errors.append(value)
    app.show_live_capture()
    app.update_idletasks()
    tab = app.live_capture_tab
    image = cv2.cvtColor(data.astronaut(), cv2.COLOR_RGB2BGR)
    app.face_recognition.db.data = {"P1": [unit(app.face_recognition.app.get(image)[0].embedding)]}
    # Force a borderline probe with an orthogonal synthetic gallery component.
    base = app.face_recognition.db.data["P1"][0]
    offset = np.roll(base,7)
    offset = unit(offset - (offset @ base)*base)
    app.face_recognition.db.data["P1"] = [unit(.46*base + np.sqrt(1-.46**2)*offset)]
    retry = Lecture("Trial",("P1",),Policy(),"09:00",retry_mirror=True)
    view, _ = app.face_recognition.observe(image,retry,"09:01")
    assert view.metrics["stability"] is not None and view.metrics["retries_mirror"] == 1
    assert view.detections[0].decision in ("review","probable")
    masked = Lecture("Trial", ("P1",), Policy(), "09:00", retry_covered=True)
    with patch("face_recognition_module.upper_face_detail", return_value=False):
        held_mask, _ = app.face_recognition.observe(image, masked, "09:01")
    assert held_mask.metrics["masked_low_detail"] == 1 and not held_mask.metrics["masked_embeddings"]
    assert held_mask.detections[0].decision == "review"
    clear_mask, _ = app.face_recognition.observe(image, masked, "09:01")
    assert clear_mask.metrics["masked_embeddings"] in (1, 2)
    app.face_recognition.db.data["P1"] = [unit(.8*base + .6*offset)]
    with patch.dict(app.face_recognition.db.data, {"other": [base]}), patch.object(
            app.face_recognition, "originals", {"other": [base]}):
        guard = Lecture("Trial", ("P1",), Policy(), "09:00", roster_check=True)
        held, _ = app.face_recognition.observe(image, guard, "09:02")
        guard.captures.append(held)
        assert guard.results() == {"P1": "Review"} and held.metrics["roster_conflicts"] == 1
        assert held.detections[0].decision == "roster conflict" and held.detections[0].sample is None
        assert "other" not in str(held.metrics)
    weak = unit(.34*base + np.sqrt(1-.34**2)*offset)
    for refs, expected in (([weak]*4 + [base], "weak support"), ([base]*5, "strong")):
        with patch.dict(app.face_recognition.db.data, {"P1": refs}), patch.object(
                app.face_recognition, "originals", {"P1": refs}):
            guard = Lecture("Trial", ("P1",), Policy(), "09:00", photo_consensus=True)
            view, _ = app.face_recognition.observe(image, guard, "09:03")
            assert view.detections[0].decision == expected
            assert view.metrics["weak_support"] == int(expected == "weak support")
    app.face_recognition.db.data["P1"] = [base]
    app.show_settings()
    app.update()
    assert set(app.settings_tab.sections)=={"Lecture"}
    app.settings_tab.select_section("Recognition")
    assert not app.settings_tab.photo_consensus.get()
    assert not app.settings_tab.retry_mirror.get() and not app.settings_tab.roster_check.get()
    app.show_live_capture()
    app.update()
    print("Stability and selective ArcFace retry passed")
    app.settings_manager.update({"sources": "0\n1", "email_enabled": False,"retry_mirror": True})
    tab.roster_file = root / "rosters.json"
    tab.roster_file.write_text('{"Trial": ["P1"]}')
    app.subject_var.set("Trial")

    class Source:
        current = image
        def __init__(self, index):
            self.stop = Event()

        def snapshot(self):
            return self.current

    def idle():
        end = time.monotonic() + 45
        while tab.busy or tab.finishing:
            app.update()
            time.sleep(.015)
            assert time.monotonic() < end, errors
        app.update()
        assert not errors, errors

    with patch("tabs.live_capture_tab.Camera", Source), patch.object(app.email_automation, "send_attendance_report") as mail:
        tab.begin_preview()
        app.update()
        readers = tuple(tab.cameras)
        assert tab.previewing and not tab.busy and not tab.lecture and not app.history.unfinished()
        with patch.object(app.face_recognition.db,"candidates",side_effect=AssertionError("Gallery used")):
            from tabs.region_map import RegionMap
            tab.check_framing()
            deadline=time.monotonic()+30
            while tab.framing_task:
                app.update()
                time.sleep(.02)
                assert time.monotonic()<deadline
            assert tab.frozen and "2 of 2" in tab.session_label.cget("text")
            assert tab.activity_title.cget("text")=="Camera check"
            assert len(tab.feed_container.winfo_children())==2
            maps = [w for row in tab.feed_container.winfo_children() for w in row.winfo_children()
                    if isinstance(w, RegionMap)]
            assert len(maps) == 2 and maps[0].regions == maps[1].regions
            assert sum(r["usable"] for r in maps[0].regions.values()) == 1
            maps[0].move(4)
            assert "No faces" in maps[0].detail.cget("text")
            assert maps[0].selected != maps[1].selected
            assert not app.history.unfinished() and not app.history.sessions()
            tab.check_framing()
            assert not tab.frozen and tab.activity_title.cget("text")=="Checkpoints"
            assert all(not widget.winfo_exists() for widget in maps)
        tab.stop_preview()
        assert all(r.stop.is_set() for r in readers)
        tab.begin_preview()
        readers = tuple(tab.cameras)
        readers[1].current = image.copy()
        with patch.object(app.face_recognition, "framing",
                          side_effect=[ValueError("simulated camera error"), (image,1,1)]):
            tab.check_framing()
            deadline = time.monotonic()+10
            while tab.framing_task:
                app.update()
                time.sleep(.02)
                assert time.monotonic() < deadline
        assert tab.frozen and not tab.framing_poll
        first, second = tab.feed_container.winfo_children()
        assert "Check failed" in first.winfo_children()[1].cget("text")
        assert "1 of 1 usable" in second.winfo_children()[1].cget("text")
        tab.check_framing()
        readers[1].current = None
        with patch.object(app.face_recognition,"framing",return_value=(image,1,1)):
            tab.check_framing()
            deadline=time.monotonic()+10
            while tab.framing_task:
                app.update()
                time.sleep(.02)
                assert time.monotonic()<deadline
        assert tab.frozen
        second=tab.feed_container.winfo_children()[1]
        assert "Offline at check" in second.winfo_children()[1].cget("text")
        other_view = cv2.flip(image, 1)
        readers[1].current = other_view
        app.settings_manager.update({"start_hidden": True})
        with patch.object(tab, "draw_preview", side_effect=AssertionError("Visible frame at startup")):
            tab.start_automated_session()
        assert tab.activity_title.cget("text")=="Checkpoints" and not tab.frozen
        assert not tab.previewing and tuple(tab.cameras)==readers
        assert tab.hidden and tab.preview_grid.canvas is None
        assert tab.clock.state_key[2:]==(2,2)
        tab.refresh_clock(time.monotonic(), {})
        assert tab.clock.state_key[2:]==(0,2)
        assert tab.hidden and tab.camera_label.cget("image") is tab.blank_image
        idle()
        assert tab.lecture.counts()["P1"] == 1 and len(tab.lecture.captures) == 2
        assert app.history.unfinished()[0][2] == 1
        assert tab.camera_label.cget("image") is tab.blank_image
        planned = tab.timing.due
        readers[1].current = None
        tab.refresh_clock(time.monotonic(), tab.current_frames())
        assert "Partial coverage" in tab.session_label.cget("text")
        assert "Offline 2" in tab.session_label.cget("text")
        Source.current = None
        tab.refresh_clock(time.monotonic(), tab.current_frames())
        tab.capture_and_process()
        assert "No cameras online" in tab.session_label.cget("text")
        assert "Capture skipped" in tab.status_label.cget("text")
        assert not tab.busy and len(tab.lecture.captures) == 2 and tab.timing.due == planned
        Source.current = image
        readers[1].current = other_view
        tab.refresh_clock(time.monotonic(), tab.current_frames())
        assert "All cameras online" in tab.session_label.cget("text")
        assert "Capture skipped" in tab.status_label.cget("text")
        Source.current = image.copy()
        tab.refresh_clock(time.monotonic(), tab.current_frames())
        assert "Video available again" in tab.status_label.cget("text")
        assert tab.timing.due == planned and len(tab.lecture.captures) == 2
        Source.current = image
        assert tab.camera_label.cget("image") is tab.blank_image
        tab.toggle_privacy()
        assert not tab.hidden and not tab.clock.winfo_manager()
        print("Camera preview, reader handoff and hidden capture passed")
        tab.upload_btn.invoke()
        app.update()
        draft = tab.report_preview
        assert draft.cover.winfo_ismapped() and len(draft.photos) == 2
        assert draft.lecture is not tab.lecture and draft.review_updates is None
        assert draft.results == tab.lecture.results() and tab.camera_active
        draft.destroy()
        first = tab.lecture.captures[0]
        assert first.metrics["total_ms"] >= first.metrics["detect_ms"]
        print("Presentation check", first.metrics, first.detections[0].spoof)
        assert first.metrics["mirror_enabled"] and first.metrics["retries_mirror"] == 0
        assert first.metrics["checked"] == 1 and 0 <= first.detections[0].spoof <= 1
        tab.capture_and_process()
        assert not tab.busy, "A repeated snapshot counted as a fresh checkpoint"
        planned = tab.timing.due
        Source.current = image.copy()
        readers[1].current = image.copy()
        with patch.object(app.face_recognition, "observe") as recognize:
            tab.capture_and_process()
            idle()
            recognize.assert_not_called()
        assert len(tab.lecture.captures) == 2 and app.history.unfinished()[0][2] == 1
        assert "Repeated images" in tab.status_label.cget("text")
        assert "Camera 2 repeated camera 1" in tab.status_label.cget("text")
        Source.current = image.copy()
        Source.current[0, 0, 0] ^= 1
        readers[1].current = image.copy()
        tab.capture_and_process()
        assert tab.timing.due == planned, "Manual capture shifted the next checkpoint"
        assert tab.busy
        tab.stop_camera(send=False)
        idle()
        assert not app.history.unfinished()
        assert app.history.dashboard()[0] == (1, 1, 0)
        assert len(list(main.REPORTS_DIR.glob("*.docx"))) == 1
        from docx import Document
        faculty = Document(next(main.REPORTS_DIR.glob("*.docx")))
        body = "\n".join(p.text for p in faculty.paragraphs)
        assert "1/1 scheduled checkpoints recorded" in body and "1 extra" in body
        assert "Repeated images skipped for cameras 2" in body
        assert "Camera 2 repeated camera 1 at checkpoint 1" in body
        assert "Views with low scene change 1" in body
        assert "Compare checkpoints 1 and 2" in next(main.REPORTS_DIR.glob("*.txt")).read_text(encoding="utf8")
        assert "Extra capture" in body and "Scheduled minute 0" in body
        print("Two-camera lecture, schedule coverage, stop during inference and report saved")
        lecture = Lecture("Trial", tuple(f"P{i}" for i in range(200)), Policy(), "09:00")
        capture, _ = app.face_recognition.observe(image, lecture, "09:10", 1, 1)
        app.history.checkpoint(lecture, [capture], [2])
        lecture.captures.append(capture)
        tab._show_attendance_result_dialog(lecture.results(), "Trial", lecture)
        app.update()
        dialog=app.grab_current()
        from tkinter import ttk
        import customtkinter as ctk
        def descendants(widget):
            for child in widget.winfo_children():
                yield child
                yield from descendants(child)
        roster=next(c for c in descendants(dialog) if isinstance(c,ttk.Treeview))
        assert not roster.winfo_ismapped()
        next(c for c in descendants(dialog) if isinstance(c,ctk.CTkButton) and c.cget("text")=="Show roster").invoke()
        app.update()
        assert len(roster.get_children())==200
        dialog.destroy()
        app.show_dashboard()
        app.update()
        import customtkinter as ctk
        button = ctk.CTkButton(app)
        with patch("tabs.dashboard_tab.messagebox.showinfo") as info, patch("tabs.dashboard_tab.messagebox.showerror") as error:
            app.dashboard_tab.recover(lecture.draft_id, button)
            idle()
            assert info.called and not error.called, error.call_args
        assert not app.history.unfinished()
        assert app.history.dashboard()[0] == (1, 2, 0)
        from tabs.insights import Insights, picture
        from tkinter import ttk
        app.deiconify()
        app.update()
        def descendants(widget):
            for child in widget.winfo_children():
                yield child
                yield from descendants(child)
        for key, *_ in app.history.sessions():
            window = Insights(app,key)
            app.update()
            for page in window.pages:
                window.nav.set(page)
                window.render(page)
                app.update()
                if page == "Timeline":
                    selector = next(c for c in descendants(window.body) if isinstance(c,ttk.Combobox))
                    selector.current(min(1,len(window.rows)-1))
                    selector.event_generate("<<ComboboxSelected>>")
                    app.update()
                    views = app.history.views(key)
                    assert picture(main.REPORTS_DIR / (key+".docx"), len(views)).size == (512,512)
                assert not errors, errors
            window.destroy()
            app.update()
        app.withdraw()
        print("All analysis pages and embedded evidence passed")
        mail.assert_not_called()
        print("200-student result dialog and dashboard recovery passed")
        for i in range(1000):
            (main.REPORTS_DIR / f"Trial_{i}.txt").touch()
        start = time.monotonic()
        app.show_reports()
        app.update()
        print(f"Reports with 1004 files rendered in {time.monotonic()-start:.2f} s")
        for show in (app.show_student_database, app.show_enrollment, app.show_live_capture):
            show()
            app.update()
        app.show_enrollment()
        enrollment = app.enrollment_tab
        app.face_recognition.db.data={}
        from core.registry import Student
        assert len(enrollment.fields)==3
        records = [Student.create("01","Sample",div) for div in ("A","B")]
        app.face_recognition.registry.register(records)
        enrollment.refresh_register()
        enrollment.select(records[1].label)
        assert [f.get() for f in enrollment.fields] == ["01","Sample","B"]
        enrollment.select("Individual registration")
        print("Three-field enrollment and repeated rolls across divisions passed")
        enrollment.validate([np.zeros_like(image),image])
        deadline=time.monotonic()+40
        while enrollment.pending:
            app.update()
            time.sleep(.02)
            assert time.monotonic()<deadline, errors
        assert len(enrollment.samples)==1, enrollment.hint.cget("text")
        assert 0 < enrollment.quality[0][0] <= 100 and "/100" in enrollment.ratings[0].cget("text")
        assert len(enrollment.crops)==1 and max(cv2.imdecode(np.frombuffer(enrollment.crops[0],np.uint8),1).shape[:2])==128
        assert "No face" in enrollment.hint.cget("text")
        enrollment.undo_last()
        assert not enrollment.samples and not enrollment.quality and not enrollment.crops
        print("Partial upload and undo passed")
        with patch("tabs.enrollment_tab.Camera", Source):
            enrollment.guide()
            reader = enrollment.reader
            assert enrollment.frame is Source.current
            enrollment.guide()
            assert enrollment.guidance_timer is None
            app.show_live_capture()
            assert reader.stop.is_set()
        panel = tab.expressions
        panel.submit([image], trial=True)
        deadline = time.monotonic() + 30
        while panel.future:
            app.update()
            time.sleep(.02)
            assert time.monotonic() < deadline
        assert panel.icon_name == "Happy"
        print("Enrollment camera lifecycle and expression model passed")
        assert not errors, errors
    app.close_window()


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        smoke(Path(folder))
