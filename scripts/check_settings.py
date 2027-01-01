"""Check settings changes, privacy and keyboard access in a temporary workspace."""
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
    from core.database import FaceDatabase
    import customtkinter as ctk
    eng=main.FaceRecognitionModule.__new__(main.FaceRecognitionModule)
    eng.terms=Terms(Path(work))
    eng.registry=eng.terms.active()
    eng.main_legacy=eng.legacy={}
    eng.db=FaceDatabase(Path(work)/"test.pkl")
    eng.refresh_gallery()
    with patch.object(main,"FaceRecognitionModule",return_value=eng):
        app=main.AttendanceApp()
    errors=[]
    app.report_callback_exception=lambda cls,val,tb:errors.append(val)
    scale = float(sys.argv[1]) if len(sys.argv) > 1 else 1.25
    factor = scale / app._get_window_scaling()
    ctk.set_window_scaling(factor)
    ctk.set_widget_scaling(factor)
    app.update()
    app.minsize(990,590)
    app.maxsize(990,590)
    app.geometry("990x590+0+0")
    app.update()
    assert abs(app.winfo_width()-990*scale)<2, app.winfo_width()

    def check_target(button):
        assert button.winfo_ismapped(), button
        assert button.winfo_height()+2 >= round(44*scale), (button,button.winfo_height(),scale)
        for child in button.winfo_children():
            if child.winfo_manager() and child.winfo_class() == "Label":
                assert child.winfo_width()+2 >= child.winfo_reqwidth(), child
        assert button.winfo_x()+button.winfo_width() <= button.master.winfo_width()+2, button
        assert button.winfo_y()+button.winfo_height() <= button.master.winfo_height()+2, button

    def key(widget, sequence):
        widget.event_generate(sequence)
        app.update()
        assert not errors, errors

    subjects = {f"Subject {i:02}": "" for i in range(18)}
    title = "Systems Design and Software Architecture for Distributed Computing Division B"
    subjects[title] = ""
    app.settings_manager.update({"faculty_emails":subjects,"subjects_configured":True})
    app.show_settings()
    app.focus_force()
    app.update()
    settings = app.settings_tab
    assert not settings.changes()
    check_target(settings.tabs)
    check_target(settings.save_button)
    key(app, "<Alt-Right>")
    assert settings.section == "Recognition"
    key(app.focus_get(), "<Alt-Right>")
    assert settings.section == "Subjects"
    assert not settings.changes()
    entry = settings.fac_entries[title]
    check_target(entry)
    assert entry.winfo_width() >= 150*scale
    entry.insert(0, "invalid-address")
    settings.select_section("Lecture")
    app.update()
    revision = app.settings_manager.revision
    with patch("tabs.settings_tab.messagebox.askyesnocancel", return_value=True), \
            patch("tabs.settings_tab.messagebox.showerror") as error:
        app.show_dashboard()
        app.update()
        assert error.called and app.current_page == "settings"
        assert app.settings_manager.revision == revision and settings.section == "Subjects"
        assert app.focus_get() == entry._entry, app.focus_get()
    canvas = settings.sections["Subjects"]._parent_canvas
    assert 0 <= entry.winfo_rooty()-canvas.winfo_rooty() <= canvas.winfo_height()-entry.winfo_height(), (
        entry.winfo_rooty(), canvas.winfo_rooty(), canvas.winfo_height(),entry.winfo_height())
    entry.delete(0, "end")
    entry.insert(0, "faculty@example.invalid")
    settings.new_sub_entry.insert(0, "New course")
    with patch("tabs.settings_tab.messagebox.showerror") as error:
        key(app.focus_get(), "<Control-s>")
        assert error.called and app.settings_manager.revision == revision
    settings.add_subject()
    app.update()
    assert settings.fac_entries[title].get() == "faculty@example.invalid"
    with patch("tabs.settings_tab.messagebox.showinfo") as info:
        key(app.focus_get(), "<Control-s>")
        assert info.called
    saved = app.settings_manager.get("faculty_emails")
    assert "New course" in saved and saved[title] == "faculty@example.invalid"
    assert not settings.changes()
    with patch("tabs.settings_tab.messagebox.askyesnocancel") as ask:
        app.show_dashboard()
        app.update()
        ask.assert_not_called()
    app.show_settings()
    app.update()
    settings = app.settings_tab
    settings.select_section("Lecture")
    settings.sources.delete("1.0", "end")
    settings.sources.insert("1.0", "rtsp://camera.invalid/fixture")
    revision = app.settings_manager.revision
    with patch("tabs.settings_tab.messagebox.askyesno", return_value=False) as warning:
        assert not settings.save_settings(notify=False)
        assert warning.called and "camera.invalid" not in str(warning.call_args)
        assert app.settings_manager.revision == revision
        settings.get_section("Recognition")
        settings.confirmation.set("Guarded")
        settings.followups.select()
        settings.coverage_checks.select()
        warning.return_value = True
        assert settings.save_settings(notify=False)
        assert app.settings_manager.get("followups") and app.settings_manager.get("coverage_checks")
        assert app.settings_manager.get("guarded_timing") and not app.settings_manager.get("paired_timing")
        assert "camera.invalid" not in settings_manager.SETTINGS_FILE.read_text()
    assert not errors, errors
    app.close_window()
    print(f"Settings shortcuts, long subjects and validation passed at {scale:.0%}")
