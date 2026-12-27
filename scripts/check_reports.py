"""Check report controls and deletion scope using only disposable sample files."""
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

    import os
    folder = reports.REPORTS_DIR
    title = "Advanced Distributed Systems and Application Development for Computer Engineering"
    a = folder / (title + " Division A.docx")
    b = folder / (title + " Division B.DOCX")
    csv = folder / (title + " Division B.csv")
    lock = folder / "~$Working.docx"
    keep = folder / "history.db"
    nested = folder / "folder.txt"
    nested.mkdir()
    for path in (a, b, csv, lock, keep):
        path.write_text("temporary")
    for i in range(1000):
        (folder / f"Trial_{i}.txt").touch()
    old = time.time() - 10*86400
    os.utime(a, (old,old))
    app.show_reports()
    app.focus_force()
    app.update()
    tab = app.reports_tab
    table = tab.table
    assert len(table.get_children()) == 1003
    for control in (tab.search, tab.formats, tab.dates, tab.remove, tab.remove_all, tab.open_button):
        check_target(control)
    key(app, "<Control-f>")
    assert app.focus_get() == tab.search._entry
    with patch.object(reports.os, "startfile") as opened, patch.object(table, "insert", side_effect=AssertionError):
        tab.search.insert(0, "division distributed")
        app.update()
        assert len(table.get_children()) == 3
        key(tab.search, "<Return>")
        opened.assert_not_called()
        key(tab.search, "<Alt-Down>")
        assert len(table.get_children()) == 2 and tab.formats.get() == "DOCX"
        key(tab.search, "<Alt-Right>")
        assert len(table.get_children()) == 1 and tab.period == "week"
        key(tab.search, "<Return>")
        opened.assert_called_once_with(b)
        assert tab.detail.cget("text") == b.name and app.focus_get() == table
        assert table.bbox(table.focus())[3]+2 >= 44*scale
        assert tab.remove_all.cget("state") == "disabled"
        with patch.object(reports.messagebox,"askyesno") as confirm:
            tab.delete_all_reports()
            confirm.assert_not_called()
        tab.search.insert("end", " missing")
        assert not table.selection() and not table.get_children()
        tab.open_report()
        opened.assert_called_once_with(b)
        tab.clear()
        assert len(table.get_children()) == 1003 and tab.remove_all.cget("state") == "normal"
    tab.search.insert(0, "division a.docx")
    key(tab.search, "<Down>")
    assert tab.selected().path == a
    with patch.object(reports.messagebox, "askyesno", return_value=False) as confirm:
        tab.remove.invoke()
        assert confirm.call_args.kwargs["default"] == "no" and a.exists()
    a.write_text("replaced after preview")
    with patch.object(reports.os, "startfile") as opened, patch.object(reports.messagebox, "showwarning") as warning:
        tab.open_report()
        app.update()
        assert warning.called and not opened.called
    assert tab.search.get() == "division a.docx" and not tab.table.selection()
    key(tab.search, "<Down>")
    def replace_selected(*args, **kwargs):
        a.write_text("different content during confirmation")
        return True

    with patch.object(reports.messagebox, "askyesno", side_effect=replace_selected), \
            patch.object(reports.messagebox, "showinfo") as result:
        tab.remove.invoke()
        app.update()
        assert a.exists() and "Skipped 1" in result.call_args.args[1]
    with patch.object(reports.messagebox, "askyesno", return_value=True), \
            patch.object(reports.messagebox, "showinfo"):
        key(tab.search, "<Down>")
        tab.remove.invoke()
        app.update()
        assert not a.exists() and b.exists()
        assert tab.search.get() == "division a.docx" and not tab.table.get_children()
    a.touch()
    key(tab.search, "<F5>")
    assert len(tab.table.get_children()) == 1 and tab.search.get() == "division a.docx"
    tab.clear()

    def add_file(*args, **kwargs):
        (folder / "Later.csv").touch()
        return True

    with patch.object(reports.messagebox, "askyesno", side_effect=add_file), \
            patch.object(reports.messagebox, "showwarning") as warning:
        tab.remove_all.invoke()
        app.update()
        assert warning.called and b.exists() and len(tab.files) == 1004
    with patch.object(reports.messagebox, "askyesno", return_value=True), \
            patch.object(reports.messagebox, "showinfo"):
        tab.remove_all.invoke()
        app.update()
        assert not tab.files and not a.exists() and not b.exists() and not csv.exists()
        assert lock.exists() and keep.exists() and nested.is_dir()
    assert not errors, errors
    print(f"Report filtering, file changes and deletion scope passed at {scale:.0%}")
    app.close_window()
