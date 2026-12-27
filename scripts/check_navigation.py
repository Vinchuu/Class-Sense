"""Time visible Windows tab changes with an isolated mock engine and temporary register."""
from statistics import median
import sys,tempfile,time
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
import main,config,settings_manager
import tabs.reports_tab as reports
with tempfile.TemporaryDirectory() as work:
    config.DATA_DIR=Path(work)
    settings_manager.SETTINGS_FILE=Path(work)/'tmp.json'
    main.REPORTS_DIR=reports.REPORTS_DIR=Path(work)/'reports'
    main.REPORTS_DIR.mkdir()
    from core.terms import Terms
    from core.registry import Student
    from ui import GOLD
    from core.database import FaceDatabase
    import customtkinter as ctk
    eng=main.FaceRecognitionModule.__new__(main.FaceRecognitionModule)
    eng.terms=Terms(Path(work))
    eng.registry=eng.terms.active()
    eng.main_legacy=eng.legacy={}
    eng.db=FaceDatabase(Path(work)/"test.pkl")
    students=[Student.create(f"{i:02}",f"Practice student {i}","A") for i in range(1,12)]
    eng.registry.register(students)
    eng.registry.recycle(students[-1].student_id)
    eng.refresh_gallery()
    with patch.object(main,"FaceRecognitionModule",return_value=eng):
        app=main.AttendanceApp()
    errors=[]
    app.report_callback_exception=lambda cls,val,tb:errors.append(val)
    app.geometry("990x590+0+0")
    app.update()
    deadline=time.monotonic()+10
    while app.warm_queue and time.monotonic()<deadline:
        app.update()
        time.sleep(.01)
    assert not app.warm_queue and not errors,errors
    assert app.live_capture_tab._expressions is None
    assert not app.live_capture_tab.previewing and not app.enrollment_tab.camera_active
    prepared = {key:app.pages[key][0] for key in ("live_capture","enrollment")}
    app.show_student_database()
    app.update()
    routes = (app.show_dashboard,app.show_settings,app.show_live_capture,app.show_enrollment,
              app.show_reports,app.show_cleanup,app.show_student_database)
    timings = []
    for iteration in range(3):
        values=[]
        for show in routes:
            start=time.perf_counter()
            show()
            app.update()
            values.append(round(1000*(time.perf_counter()-start)))
            assert not errors,errors
            assert app.nav_buttons[app.current_page][0].cget("fg_color")==GOLD
            assert app.main_frame.winfo_ismapped()
            assert sum(f.winfo_ismapped() for f,_ in app.pages.values())==1
        timings.append(values)
        print("Round",iteration+1,values,flush=True)
    print("All switches median",median(sum(timings,[])),"ms. Repeat median",median(sum(timings[1:],[])),"ms")
    assert len(app.pages)==7
    assert all(app.pages[key][0] is frame for key,frame in prepared.items())
    def find_entry(parent):
        for child in parent.winfo_children():
            if isinstance(child,ctk.CTkEntry):
                return child
            result = find_entry(child)
            if result is not None:
                return result
    original = app.main_frame
    find_entry(original).insert(0,"Practice")

    app.navigate("students",app.show_student_database)
    assert app.main_frame is original
    app.navigate("dashboard",app.show_dashboard)
    app.navigate("students",app.show_student_database)
    assert app.main_frame is original and find_entry(original).get()=="Practice"
    eng.registry.register([Student.create("20","New student","B")])
    app.show_reports()
    app.show_student_database()
    assert not original.winfo_exists()
    app.show_settings()
    settings=app.settings_tab
    from tabs.board_check import BoardCheck
    def buttons(parent):
        for child in parent.winfo_children():
            if isinstance(child,ctk.CTkButton):
                yield child
            yield from buttons(child)
    next(b for b in buttons(app.main_frame) if b.cget("text")=="Board check").invoke()
    app.update()
    dialog=app.grab_current()
    assert isinstance(dialog,BoardCheck)
    dialog.destroy()
    assert settings.schedule_hint.cget("text").startswith("6 captures")
    settings.analysis_interval.delete(0, "end")
    assert "whole minutes" in settings.schedule_hint.cget("text")
    settings.analysis_interval.insert(0, "61")
    assert "interval" in settings.schedule_hint.cget("text")
    settings.analysis_interval.delete(0, "end")
    settings.analysis_interval.insert(0, "15")
    assert "15, 30, 45 min" in settings.schedule_hint.cget("text")
    settings.select_section("Email")
    with patch("tabs.settings_tab.messagebox.askyesnocancel", return_value=None) as ask:
        app.show_dashboard()
        assert app.current_page == "settings" and settings.analysis_interval.get() == "15"
        assert ask.call_args.kwargs["default"] == "cancel"
        assert app.close_window() is False and app.winfo_exists()
    with patch("tabs.settings_tab.messagebox.askyesnocancel", return_value=True):
        app.show_dashboard()
    assert app.settings_manager.get("analysis_interval") == 15
    app.show_settings()
    assert settings.section=="Lecture"
    settings.sources.delete("1.0","end")
    settings.sources.insert("1.0","rtsp://example.invalid/test")
    with patch("tabs.settings_tab.messagebox.askyesnocancel", return_value=False) as ask:
        app.show_dashboard()
        assert "example.invalid" not in str(ask.call_args)
    assert "settings" not in app.pages
    app.show_settings()
    assert "example.invalid" not in settings.sources.get("1.0","end")
    with patch("tabs.settings_tab.messagebox.showinfo") as info, patch("tabs.settings_tab.messagebox.showerror") as error:
        assert not settings.start_hidden.get()
        settings.start_hidden.select()
        settings.save_settings()
        assert settings_manager.SettingsManager().get("start_hidden") is True
        assert info.called and not error.called,error.call_args
    app.show_enrollment()
    form=app.enrollment_tab
    form.next_pending()
    form.samples=[(b"unsaved",None)]
    with patch("tabs.enrollment_tab.messagebox.askyesno",return_value=False):
        app.navigate("reports",app.show_reports)
    assert app.nav_buttons["enrollment"][0].cget("fg_color")==GOLD
    assert app.current_page=="enrollment" and form.samples
    with patch("tabs.enrollment_tab.messagebox.askyesno",return_value=True):
        app.show_reports()
    app.show_enrollment()
    assert not form.samples and form.selected_id is None and not form.camera_active
    assert not errors,errors
    app.close_window()
    print("Page reuse, refresh, settings privacy and enrollment guards passed")
