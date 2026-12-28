"""Exercise keyboard controls and logical touch sizes at a simulated app scale."""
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
    from tabs.subject_picker import SubjectPicker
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

    for button, _, label in app.nav_buttons.values():
        check_target(button)
        assert label.winfo_x()+label.winfo_reqwidth() <= button.winfo_width(), label
    check_target(app.board_button)
    live = app.nav_buttons["live_capture"][0]
    live.focus_force()
    app.update()
    assert live.cget("border_width") == 3
    key(live, "<Return>")
    deadline = time.monotonic()+5
    while app.current_page != "live_capture" and time.monotonic() < deadline:
        app.update()
    assert app.current_page == "live_capture"
    tab = app.live_capture_tab
    title = "Advanced Distributed Systems and Application Development for Computer Engineering"
    names = [title+" Division A", title+" Division B", "Networks"]
    tab.set_subjects(names)
    app.update()
    for button in (tab.subject_dropdown, tab.roster_btn, tab.start_btn, tab.capture_btn,
                   tab.try_btn, tab.extras, tab.upload_btn):
        check_target(button)
    tab.subject_dropdown.focus_force()
    app.update()
    key(tab.subject_dropdown, "<Tab>")
    assert app.focus_get() == tab.roster_btn, app.focus_get()
    key(tab.roster_btn, "<Shift-Tab>")
    assert app.focus_get() == tab.subject_dropdown, app.focus_get()
    key(tab.subject_dropdown, "<space>")
    picker = app.grab_current()
    assert isinstance(picker, SubjectPicker)
    check_target(picker.confirm)
    assert app.focus_get() == picker.search._entry, app.focus_get()
    picker.query.set("distributed division")
    app.update()
    assert len(picker.visible) == 2 and picker.confirm.cget("state") == "disabled"
    key(picker.search, "<Return>")
    assert app.grab_current() == picker
    key(picker.search, "<Down>")
    key(picker.search, "<Down>")
    assert picker.detail.cget("text") == names[1]
    assert picker.detail.winfo_height()+2 >= picker.detail.winfo_reqheight()
    key(picker.search, "<Return>")
    assert app.subject_var.get() == names[1]
    assert "…" in tab.subject_dropdown.cget("text") and " B" in tab.subject_dropdown.cget("text")
    tab.subject_dropdown.invoke()
    app.update()
    picker = app.grab_current()
    picker.query.set("Division B")
    app.update()
    assert picker.visible == ["1"] and picker.detail.cget("text") == names[1]
    picker.query.set("unknown")
    app.update()
    assert not picker.visible and picker.confirm.cget("state") == "disabled"
    assert app.focus_get() == picker.search._entry, app.focus_get()
    key(picker.search, "<Escape>")
    assert app.subject_var.get() == names[1] and app.grab_current() is None
    assert app.focus_get() == tab.subject_dropdown, app.focus_get()
    assert not errors, errors
    from tkinter import ttk

    def children(widget):
        for child in widget.winfo_children():
            yield child
            yield from children(child)

    sample = [Student.create(f"{i//2:03}", f"Student {i}", "AB"[i%2]) for i in range(200)]
    records = {student.student_id: student for student in sample}
    saved = tab.read_rosters()
    with patch("tabs.live_capture_tab.get_all_subjects", return_value=names), \
            patch.object(eng, "get_all_students", return_value=list(records)), \
            patch.object(eng.registry, "students", return_value=records):
        tab.edit_roster()
    dialog = app.grab_current()
    dialog.geometry("570x450")
    app.update()
    rows = next(w for w in children(dialog) if isinstance(w, ttk.Treeview))
    search = next(w for w in children(dialog) if isinstance(w, ctk.CTkEntry))
    buttons = {w.cget("text"): w for w in children(dialog) if isinstance(w, ctk.CTkButton)}
    for button in buttons.values():
        check_target(button)
    assert len(rows.get_children()) == 200 and app.focus_get() == search._entry
    search.insert(0, "=001")
    key(search, "<KeyRelease-1>")
    assert len(rows.get_children()) == 2
    key(search, "<Alt-Down>")
    assert rows.get_children() == (sample[2].student_id,)
    key(search, "<Down>")
    assert app.focus_get() == rows and rows.bbox(rows.focus())[3]+2 >= 44*scale
    key(rows, "<space>")
    assert rows.set(rows.focus(), "selected") == "Yes"
    key(rows, "<Control-z>")
    assert not rows.set(rows.focus(), "selected")
    key(rows, "<Control-y>")
    assert rows.set(rows.focus(), "selected") == "Yes"
    key(rows, "<Alt-Down>")
    assert rows.get_children() == (sample[3].student_id,)
    buttons["Add visible"].invoke()
    key(search, "<Alt-Down>")
    assert all(rows.set(i, "selected") for i in rows.get_children())
    only = next(w for w in children(dialog) if isinstance(w, ctk.CTkCheckBox))
    only.toggle()
    key(search, "<Down>")
    key(rows, "<Up>")
    assert rows.focus() == sample[2].student_id
    key(rows, "<space>")
    assert rows.focus() == sample[3].student_id and len(rows.get_children()) == 1
    key(rows, "<space>")
    assert not rows.get_children() and app.focus_get() == search._entry
    buttons["Undo"].invoke()
    assert rows.get_children() == (sample[3].student_id,)
    key(search, "<Escape>")
    assert app.focus_get() == tab.roster_btn
    assert app.grab_current() is None and tab.read_rosters() == saved
    with patch("tabs.live_capture_tab.Camera"), patch.object(tab, "update_camera_feed"):
        tab.begin_preview()
        app.update()
        check_target(tab.stop_preview_btn)
        check_target(tab.check_btn)
        tab.stop_preview()
    assert not errors, errors
    with patch.object(eng.registry, "students", return_value=records):
        app.show_student_database()
        app.update()
        directory = app.students_tab.search
        grid = next(w for w in children(app.main_frame) if isinstance(w, ttk.Treeview))
        actions = {w.cget("text"): w for w in children(app.main_frame)
                   if isinstance(w, ctk.CTkButton) and w.winfo_ismapped()}
        for label in ("Select all", "Register tools", "Open enrollment", "Clear", "Edit profile",
                      "Complete enrollment", "Reset updates", "Delete"):
            check_target(actions[label])
        app.focus_force()
        app.update()
        key(app, "<Control-f>")
        assert app.focus_get() == directory._entry
        directory.insert(0, "=001")
        key(directory, "<KeyRelease-1>")
        assert len(grid.get_children()) == 2
        key(directory, "<Down>")
        assert app.focus_get() == grid and not grid.selection()
        assert grid.bbox(grid.focus())[3]+2 >= 44*scale
        key(grid, "<space>")
        assert len(grid.selection()) == 1
        key(grid, "<Return>")
        editor = app.grab_current()
        fields = [w for w in children(editor) if isinstance(w, ctk.CTkEntry)]
        assert len(fields) == 3 and app.focus_get() == fields[0]._entry
        for control in children(editor):
            if isinstance(control, (ctk.CTkButton, ctk.CTkEntry)):
                check_target(control)
        key(fields[0], "<Escape>")
        assert app.grab_current() is None
        grid.focus_force()
        app.update()
        key(grid, "<Control-Down>")
        assert len(grid.selection()) == 1 and grid.focus() == sample[3].student_id
        key(grid, "<space>")
        assert len(grid.selection()) == 2
        key(grid, "<Control-a>")
        assert len(grid.selection()) == 2
        with patch("tkinter.simpledialog.askstring", return_value="C"), \
             patch("tabs.students_tab.messagebox.showwarning") as warning, \
             patch("tabs.students_tab.messagebox.askyesno") as confirm:
            actions["Edit profile"].invoke()
            assert warning.called and "001" in warning.call_args.args[1] and not confirm.called
        directory.insert("end", " @A")
        with patch("tkinter.simpledialog.askstring") as destination:
            actions["Edit profile"].invoke()
            assert not destination.called and not grid.selection()
        assert grid.get_children() == (sample[2].student_id,)
        key(grid, "<Control-f>")
        key(directory, "<Alt-Right>")
        assert len(grid.get_children()) == 1
        key(directory, "<Alt-Right>")
        assert not grid.get_children()
        actions["Clear"].invoke()
        app.update()
        key(directory, "<Alt-Down>")
        assert len(grid.get_children()) == 100 and not grid.selection()
        assert not errors, errors
    print(f"Keyboard, long titles and touch sizes passed at {scale:.0%}", app.winfo_width(), app.winfo_height())
    app.close_window()
