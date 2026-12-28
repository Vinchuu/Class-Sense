"""Offline Day 3 recovery exercise, with identical subject names and different drafts."""
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from types import SimpleNamespace
from unittest.mock import patch
from tkinter import ttk
import sys

import customtkinter as ctk
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import ui
from core.attendance import Capture, Lecture, Policy
from core.history import History
from report_generator import ReportGenerator
from tabs.dashboard_tab import DashboardTab
from tabs.live_capture_tab import LiveCaptureTab


def check(app, root, worker):
    history = app.history = History(root / "reports")
    app.face_recognition = SimpleNamespace(get_all_students=lambda: [])
    app.report_generator = ReportGenerator()
    tab = app.live_capture_tab = LiveCaptureTab.__new__(LiveCaptureTab)
    tab.app, tab.worker, tab.busy, tab.lecture = app, worker, False, None
    app.show_settings = app.show_enrollment = app.show_live_capture = lambda: None
    dashboard = DashboardTab(app)
    pane = ctk.CTkFrame(app)
    pane.pack(fill="both", expand=True)

    def refresh():
        for widget in pane.winfo_children():
            widget.destroy()
        dashboard.render(pane)
        app.update_idletasks()

    def wait():
        deadline = monotonic()+15
        while tab.busy:
            app.update()
            sleep(.01)
            assert monotonic() < deadline
        app.update()

    app.show_dashboard = refresh
    refresh()
    data = BytesIO()
    Image.new("RGB", (120, 90), "green").save(data, "JPEG")
    keys = []
    for i in range(3):
        lecture = Lecture("DBMS", ("A", "B"), Policy(), f"{9+i:02}:00:00", term="S2")
        keys.append(lecture.draft_id)
        for point in (1, 2):
            history.checkpoint(lecture, [Capture(f"{9+i:02}:{point*10:02}:00", [], data.getvalue(), c, point)
                                         for c in (1, 2)], [])
    with history.connect() as db:
        db.execute("UPDATE drafts SET header=? WHERE id=?", (b"damaged", keys[2]))
    refresh()
    dashboard.open_drafts()
    app.update()
    dialog = app.grab_current()
    assert len(dialog.records) == 3 and dialog.save.cget("state") == "disabled"
    dialog.table.selection_set(str(next(i for i, r in enumerate(dialog.records) if not r["readable"])))
    app.update()
    assert dialog.save.cget("state") == "disabled"
    dialog.search.insert(0, "#" + keys[0][:8])
    dialog.filter()
    assert len(dialog.table.get_children()) == 1
    dialog.table.selection_set(dialog.table.get_children()[0])
    app.update()
    assert "Available until" in dialog.result.cget("text")
    dialog.search.insert("end", " nosuchsubject")
    with patch.object(dashboard, "recover") as recover:
        dialog.submit()
        assert not recover.called and not dialog.locked and not dialog.table.selection()
    dialog.search.delete(0, "end")
    dialog.search.insert(0, "#"+keys[0][:8])
    dialog.search.focus_force()
    app.update()
    dialog.search.event_generate("<Down>")
    app.update()
    assert app.focus_get() == dialog.table and dialog.choose()["key"] == keys[0]
    with history.connect() as db:
        db.execute("UPDATE draft_views SET image=? WHERE draft=? AND checkpoint=1 AND camera=2",
                   (b"damaged", keys[0]))
    with patch("tabs.live_capture_tab.logger.exception"):
        dialog.check.invoke()
        wait()
        assert "checkpoint 1, camera 2" in dialog.result.cget("text")
        with patch("tabs.dashboard_tab.messagebox.showerror") as damaged:
            dialog.submit()
            wait()
            assert damaged.called and not history.sessions() and history.unfinished_count() == 3
    dialog.search.delete(0, "end")
    dialog.search.insert(0, "dbms 10:00 S2")
    dialog.filter()
    assert len(dialog.table.get_children()) == 1
    dialog.table.selection_set(dialog.table.get_children()[0])
    app.update()
    assert "10:20:00" in dialog.detail.cget("text") and "4 camera views" in dialog.detail.cget("text")
    assert dialog.choose()["key"] == keys[1]
    dialog.check.invoke()
    wait()
    assert "Images checked: 4" in dialog.result.cget("text")
    assert not history.sessions() and history.unfinished_count() == 3
    tab.busy = True
    dialog.submit()
    assert not dialog.locked
    tab.busy = False
    with patch("tabs.live_capture_tab.logger.exception"), patch("tabs.dashboard_tab.messagebox.showerror") as error, patch.object(
            app.report_generator, "lecture_report", side_effect=OSError("test failure")):
        dialog.submit()
        wait()
        assert error.called and not dialog.locked and len(history.unfinished()) == 3
    with patch("tabs.dashboard_tab.messagebox.showinfo") as info, patch("report_generator.REPORTS_DIR", history.reports):
        dialog.submit()
        dialog.submit()
        dialog.cancel()
        wait()
        assert info.call_count == 1
    assert {r[0] for r in history.unfinished()} == {keys[0], keys[2]}
    assert len(history.sessions()) == 1 and history.sessions()[0][2] == "10:00:00"
    assert len(list(history.reports.glob("*.docx"))) == 1
    # Reuse the first visible card across a page change and a status search.
    with history.connect() as db:
        for i in range(27):
            key = f"trial-{i:06}"
            db.execute("INSERT INTO lectures VALUES(?,?,?,?,?,?,?)",
                       (key, "2026-10-01", "Networks", "09:00", "10:00", 2, key))
            db.execute("INSERT INTO observations VALUES(?,?,?,?,?)", (key, "A", "Alpha", "Present", 2))
            status = "Not detected" if i % 2 else "Review"
            db.execute("INSERT INTO observations VALUES(?,?,?,?,?)", (key, "B", "Beta", status, 0))
    refresh()
    def widgets(parent):
        for child in parent.winfo_children():
            yield child
            yield from widgets(child)
    def button(text):
        return next(w for w in widgets(pane) if isinstance(w, ctk.CTkButton) and w.cget("text")==text)
    search = next(w for w in widgets(pane) if isinstance(w, ctk.CTkEntry))
    mode = next(w for w in widgets(pane) if isinstance(w, ctk.CTkOptionMenu))
    first = next(w for w in widgets(pane) if hasattr(w, "update_lecture"))
    search.insert(0, "nonexistent")
    with patch.object(dashboard, "open_analysis") as open_analysis:
        first.action()
        assert not open_analysis.called
    search.delete(0, "end")
    search.insert(0, "09:00 networks")
    mode.set("Not detected")
    mode.cget("command")("Not detected")
    app.update()
    search.focus_force()
    app.update()
    search.event_generate("<Return>")
    app.update()
    assert app.grab_current() is None and app.focus_get() == first._canvas
    first._canvas.event_generate("<Down>")
    app.update()
    assert app.focus_get() != first._canvas
    button("Older lectures").invoke()
    app.update()
    assert first.winfo_ismapped()
    first.action()
    app.update()
    window = app.grab_current()
    assert window.key == "trial-000001"
    assert history.find_lectures("net #000001")[0][-1] == window.key
    roster = next(w for w in widgets(window) if isinstance(w, ttk.Treeview))
    assert len(roster.get_children()) == 1
    assert roster.item(roster.get_children()[0], "values")[0] == "Beta"
    window.switch()
    app.update()
    picker = app.grab_current()
    picker.query.set("Networks")
    picker.status.set("Not detected")
    picker.refresh()
    assert len(picker.keys) == 12 and picker.older.cget("state") == "normal"
    assert picker.confirm.cget("state") == "disabled"
    picker.older.invoke()
    assert picker.keys == ["trial-000001"]
    picker.newer.invoke()
    picker.table.selection_set("0")
    picker.open_selected()
    app.update()
    assert window.key == "trial-000025"
    roster = next(w for w in widgets(window.box) if isinstance(w, ttk.Treeview))
    assert len(roster.get_children()) == 1
    window.destroy()
    button("Reset").invoke()
    app.update()
    assert not search.get() and mode.get() == "All lectures"
    print("Register paging, combined search, correct lecture and filtered roster passed")
    print("Empty register, duplicate subjects, damaged draft, retry and single export passed")


if __name__ == "__main__":
    app = ctk.CTk()
    errors = []
    app.report_callback_exception = lambda cls, exc, tb: errors.append(exc)
    try:
        ctk.set_appearance_mode("Light")
        ui.setup(app)
        app.geometry("900x570")
        with TemporaryDirectory() as work, ThreadPoolExecutor(1) as worker:
            check(app, Path(work), worker)
        assert not errors, errors
    finally:
        app.destroy()
