"""Windows enrollment walkthrough with a disposable database and no cameras."""
import sys
import time
import tempfile
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"src"))
import main, config, settings_manager
from tabs import reports_tab as reports

with tempfile.TemporaryDirectory() as work:
    config.DATA_DIR = Path(work)
    settings_manager.SETTINGS_FILE = Path(work)/"settings.json"
    main.REPORTS_DIR = reports.REPORTS_DIR = Path(work)/"reports"
    main.REPORTS_DIR.mkdir()
    eng = SimpleNamespace(registry=None,get_all_students=lambda:[], db=SimpleNamespace(data={}), labels={}, legacy={}, originals={}, recent={})
    with patch.object(main,"FaceRecognitionModule",return_value=eng):
        app = main.AttendanceApp()
    import customtkinter as ctk
    scale = float(sys.argv[1]) if len(sys.argv)>1 else app._get_window_scaling()
    factor = scale / app._get_window_scaling()
    ctk.set_window_scaling(factor)
    ctk.set_widget_scaling(factor)
    app.update()
    app.minsize(990,590)
    app.maxsize(990,590)
    app.geometry("990x590+0+0")
    app.update()
    from core.registry import Student, Registry
    from tabs.register_review import RegisterReview
    eng.registry = Registry(Path(work)/'students.sqlite')
    errors = []
    app.report_callback_exception = lambda cls,exc,tb:errors.append(exc)

    def key(sequence):
        app.focus_get().event_generate(sequence)
        app.update()
        assert not errors, errors

    def wait_for_review(dialog):
        deadline = time.monotonic()+30
        while dialog.pending is not None:
            app.update()
            time.sleep(.015)
            assert not errors and time.monotonic()<deadline,errors
        app.update()
        assert not errors, errors

    initial = Student.create("01","Demo student 1","A")
    eng.registry.register([initial])
    app.show_enrollment()
    form = app.enrollment_tab
    file = Path(work)/"Second year.csv"
    file.write_text("Roll,Name,Division\n01,Demo student 1,A\n02,Demo student 2,A\n01,Demo student 3,B\n03,Demo student 4,A\n01,Different student,A\n04,,B\n05,Demo student 5,\n")
    from threading import Event
    started, release = Event(), Event()
    def slow_read(*args):
        started.set()
        release.wait(5)
        return ()
    with patch("tabs.register_review.review_register",side_effect=slow_read):
        cancelled = RegisterReview(app,file,form.imported)
        try:
            assert started.wait(3)
            app.update()
            owned = set(cancelled._tclCommands)
            def scheduled():
                return app.tk.splitlist(app.tk.call("after", "info"))
            timers = {timer for timer in scheduled()
                      if app.tk.splitlist(app.tk.call("after", "info", timer))[0] in owned}
            assert timers
            cancelled.cancel()
            assert not cancelled.winfo_exists() and timers.isdisjoint(scheduled())
        finally:
            release.set()
    dialog = RegisterReview(app,file,form.imported)
    wait_for_review(dialog)
    assert dialog.blocked and len(dialog.table.get_children())==3
    dialog.filter_text.set("=absent")
    assert not dialog.table.get_children() and dialog.submit.cget("state") == "disabled"
    dialog.filter_text.set("")
    dialog.mode.set("All rows")
    dialog.render_rows("All rows")
    assert len(dialog.table.get_children())==7
    dialog.commit()
    assert len(eng.registry.students())==1
    file.write_text("Roll,Name,Division\n01,Demo student 1,A\n02,Demo student 2,A\n01,Demo student 3,B\n03,Demo student 4,A\n")
    dialog.recheck.invoke()
    wait_for_review(dialog)
    assert dialog.additions==3
    original = file.read_text()
    file.write_text(original.replace("student 4", "student 5"))
    with patch("tabs.register_review.messagebox.showerror") as error:
        dialog.submit.invoke()
        wait_for_review(dialog)
        assert error.called and dialog.submit.cget("state") == "disabled"
    assert len(eng.registry.students()) == 1
    dialog.filter_text.set("=02")
    assert dialog.submit.cget("state") == "disabled"
    file.write_text(original)
    dialog.recheck.invoke()
    wait_for_review(dialog)
    assert not dialog.stale and dialog.submit.cget("state") == "normal"
    dialog.destroy()
    assert len(eng.registry.students())==1
    dialog = RegisterReview(app,file,form.imported)
    wait_for_review(dialog)
    dialog.filter_text.set("=01 @B")
    assert len(dialog.table.get_children()) == 1 and dialog.additions == 3
    with patch("tabs.register_review.messagebox.askyesno", return_value=False) as confirm:
        dialog.submit.invoke()
        assert "1 of 3" in confirm.call_args.args[1] and confirm.call_args.kwargs["default"] == "no"
        assert dialog.pending is None and len(eng.registry.students()) == 1
    with patch("tabs.register_review.messagebox.askyesno", return_value=True), \
            patch("tabs.enrollment_tab.messagebox.showinfo"):
        dialog.submit.invoke()
        dialog.cancel()
        wait_for_review(dialog)
    app.update()
    assert len(form.waiting)==4 and len(eng.registry.students())==4
    app.focus_force()
    app.update()
    key("<Control-f>")
    assert app.focus_get() == form.search._entry
    for control in (*form.controls, form.undo, form.search, form.register, form.next_button):
        assert control.winfo_ismapped() and control.winfo_height()+2 >= 44*scale, control
        assert control.winfo_width()+2 >= control.winfo_reqwidth(), control
    form.search.insert(0, "=01")
    with patch("tabs.enrollment_tab.filedialog.askopenfilenames") as choose:
        form.upload()
        assert not choose.called
    assert len(form.matches) == 2 and form.needs_choice()
    assert all(button.cget("state") == "disabled" for button in form.controls[1:4])
    key("<Down>")
    assert form.selected_id == initial.student_id
    key("<Down>")
    assert form.fields[2].get() == "B" and form.search.get() == "=01"
    key("<Up>")
    assert form.selected_id == initial.student_id
    form.search.insert("end", " @B")
    key("<KeyRelease-b>")
    assert len(form.matches) == 1 and form.fields[2].get() == "B"
    form.next_button.invoke()
    assert form.fields[2].get() == "B" and form.search.get() == "=01 @B"
    form.search.insert("end", " missing")
    key("<KeyRelease-g>")
    assert not form.matches and form.needs_choice() and not form.selected_id
    key("<Escape>")
    assert not form.needs_choice() and form.fields[0].cget("state") == "normal"
    form.start_queue([initial.student_id])
    assert len(form.waiting) == 1
    app.show_student_database()
    app.show_enrollment()
    app.update()
    assert not form.queue_ids and len(form.waiting) == 4
    form.select(initial.label)
    assert form.fields[0].cget("state")=="disabled"
    # Simulate a late photo result from the previous profile.
    from concurrent.futures import Future
    late = Future()
    with patch.object(form.worker, "submit", return_value=late):
        form.validate([object()])
        assert form.pending is late and form.search.cget("state") == "disabled"
        with patch("tabs.enrollment_tab.messagebox.askyesno", return_value=True):
            form.next_pending()
            assert form.selected_id == initial.student_id
            other = next(s for s in form.waiting.values() if s.division == "B")
            form.select(other.label)
        late.set_result(([], [], None, ["old result"], [], None))
        time.sleep(.1)
        app.update()
        assert form.selected_id == other.student_id and not form.samples and not form.pending
        assert "old result" not in form.hint.cget("text")
        form.select(initial.label)
    form.samples.append((b"temporary",None))
    form.lock_search()
    assert form.search.cget("state")=="disabled"
    form.filter_waiting(None)
    with patch('tabs.enrollment_tab.messagebox.askyesno',return_value=False):
        form.select("Individual registration")
        app.show_student_database()
    assert form.samples and app.current_page=="enrollment" and form.register.get()==initial.label
    with patch('tabs.enrollment_tab.messagebox.askyesno',return_value=True):
        form.select("Individual registration")
    assert not form.samples and form.fields[0].cget("state")=="normal"
    file.write_text("Roll,Name,Division\n"+"".join(f"{i},Example {i},C\n" for i in range(205)))
    dialog = RegisterReview(app,file,form.imported)
    wait_for_review(dialog)
    assert len(dialog.table.get_children())==100
    dialog.geometry("680x465")
    dialog.focus_force()
    app.update()

    key("<Control-f>")
    assert app.focus_get() == dialog.search._entry
    key("<Alt-Right>")
    assert dialog.current_mode == "New"
    key("<Alt-Right>")
    assert dialog.current_mode == "Existing" and dialog.submit.cget("state") == "disabled"
    key("<Alt-Right>")
    key("<Down>")
    assert app.focus_get() == dialog.table
    for button in (dialog.recheck, dialog.close_button, dialog.next_page, dialog.previous,
                   dialog.submit, dialog.mode, dialog.search):
        assert button.winfo_ismapped() and button.winfo_height()+2 >= 44*scale, button
        assert button.winfo_width()+2 >= button.winfo_reqwidth(), button
    assert dialog.table.bbox("0")[3]+2 >= 44*scale
    assert dialog.table.bbox("0")[1]+dialog.table.bbox("0")[3] <= dialog.table.winfo_height(), dialog.table.winfo_height()
    assert "105 are outside" in dialog.note.cget("text")
    key("<Control-Next>")
    assert dialog.offset == 100
    key("<Control-Next>")
    assert dialog.offset == 200 and dialog.page_new == 5
    with patch("tabs.register_review.messagebox.askyesno", return_value=False) as confirm:
        dialog.submit.invoke()
        assert "5 of 205" in confirm.call_args.args[1] and dialog.pending is None
    assert len(dialog.table.get_children())==5
    dialog.previous.invoke()
    assert dialog.offset==100 and len(dialog.rows)==205
    dialog.filter_text.set("=204 @c")
    assert dialog.offset == 0 and dialog.table.get_children() == ("204",)
    assert dialog.additions == 205 and dialog.submit.cget("text") == "Import 205 new"
    dialog.filter_text.set("=204 @B")
    assert not dialog.table.get_children() and "No matching" in dialog.detail.cget("text")
    assert dialog.submit.cget("state") == "disabled"
    key("<Escape>")
    assert dialog.winfo_exists() and not dialog.filter_text.get()
    assert len(dialog.table.get_children()) == 100
    dialog.cancel()
    assert len(eng.registry.students())==4
    app.close_window()
    print("Import preview, cancel, commit, pending identity and photo protection passed")