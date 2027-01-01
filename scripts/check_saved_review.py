"""Exercise stored lecture navigation without a camera or installed register."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from tkinter import ttk
from time import monotonic, sleep
from threading import Event
from unittest.mock import patch
import sys

import customtkinter as ctk
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from core.attendance import Capture, Detection, Lecture, Policy
from core.history import History
from report_generator import ReportGenerator
from tabs.insights import Insights, TimelinePreview, highlighted_picture
import ui


def widgets(parent):
    for child in parent.winfo_children():
        yield child
        yield from widgets(child)


def find(panel, kind):
    return next(w for w in widgets(panel) if isinstance(w, kind))


def wait_for(app, ready):
    end = monotonic()+8
    while not ready():
        app.update()
        assert monotonic() < end, "Timed out awaiting evidence"
        sleep(.01)
    app.update()


def sample(folder, count):
    ids = tuple(f"Student {i:03}" for i in range(count))
    lecture = Lecture(f"Trial {count}", ids, Policy(), "09:00")
    lecture.labels = {k: f"A / {i:03}   {k}" for i,k in enumerate(ids)}
    for i in range(12):
        buffer = BytesIO()
        Image.new("RGB", (800+i, 450), "#244136").save(buffer, "JPEG")
        faces = [Detection((20, 20, 100, 120), key, .85, "strong") for key in ids[:-2]]
        if count == 10 and i == 0:
            faces.append(Detection((130,90,180,144), ids[-1], .56, "probable"))
        if i in (5, 7):
            faces.append(Detection((125, 90, 180, 144), ids[-2], .45, "review"))
        lecture.captures.append(Capture(f"09:{i//2*10:02}", faces, buffer.getvalue(), 1+i%2, 1+i//2))
    for capture in lecture.captures[::2]:
        capture.metrics.update(mode="Fast", total_ms=100, detect_ms=20, embed_ms=70, embedded=10,
                               cells=[[1, 1]]+[[0,0] for _ in range(11)],
                               region_quality={"A1":{"seen":1,"usable":1,"dark":1}})
    lecture.captures[5].metrics["similar_point"] = 1
    lecture.captures[0].metrics["duplicate_feeds"] = ["Camera 3 repeated camera 1 at checkpoint 1"]
    with patch("report_generator.REPORTS_DIR", folder):
        return Path(ReportGenerator().lecture_report(lecture, "10:00")[0]).stem


def check(app, folder):
    from tabs.experiment_panel import ExperimentPanel
    root = folder.parent / "test-output"
    from core.experiment_output import staged_run, OUTPUTS
    with staged_run(root / "experiments", {}) as (trial, published):
        for name in OUTPUTS:
            (trial / name).write_text("fixture")
        (trial / "report.html").write_text("fixture")
        (trial / "summary.csv").write_text(
            "checkpoints,gallery,rule,f1,true_marks,false_marks,present_review,present_undetected,absent_review,absent_undetected\n"
            "6,Adaptive,Standard,0.97,918,12,36,6,0,228\n")
        (trial/"validation.csv").write_text(
            "visitor_points,rule,true_marks,false_marks,present_review,present_undetected,absent_review,absent_undetected,false_marks_prevented,extra_misses,recall\n"
            "1,Paired,1843,0,64,13,22,458,3,1,0.959896\n")
        (trial/"visitors.csv").write_text(
            "gallery,rule,true_marks,false_marks,present_review,present_undetected,absent_review,absent_undetected,false_marks_prevented,extra_misses,recall\n"
            "Half enrolled,Paired,1500,6,80,20,14,380,6,2,0.9375\n")
        (trial/"support.csv").write_text((trial/"visitors.csv").read_text().replace("Half enrolled,Paired","Mixed,On"))
        (trial/"images.csv").write_text(
            "target_px,projected_px,transform,mode,detected_px,target_detected,target_embedded,outcome,sigma_px,gain,detections,usable,processing_ms,proposal,frame_sha256\n"
            "16,16.02,Blur,Fast,,0,0,not found,1.5,1.0,0,0,12.5,Not detected,aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\n"
            "16,16.02,Blur,Balanced,17,1,0,poor quality,1.5,1.0,1,0,20.0,Not detected,aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\n")
    trial = published
    with patch("tabs.experiment_panel.BASE_DIR", root):
        panel = ExperimentPanel(app)
        app.update()
        panel.day20.invoke()
        app.update()
        dash = panel.dashboard
        assert len(dash.reconstruction.get_children()) == 5
        assert dash.matrix.item(dash.matrix.get_children()[1], "values")[1:] == ("6", "114", "280")
        assert len(dash.visitors.get_children()) == 6
        assert dash.cameras.item(dash.cameras.get_children()[2], "values")[1:3] == ("6", "1556")
        assert dash.results.item(dash.results.get_children()[1], "values")[1] == "40"
        dash.refresh("Camera outage")
        assert dash.results.item(dash.results.get_children()[1], "values")[1] == "20"
        dash.close()
        app.update()
        assert panel.grab_current() == panel
        assert panel.folder == trial and len(panel.summary.get_children()) == 1
        assert "1,200" in panel.status.cget("text")
        panel.show_rows("Returning visitors")
        assert "2,400" in panel.status.cget("text")
        assert panel.summary.item(panel.summary.get_children()[0], "values")[4:6] == ("3","1")
        panel.show_rows("Semester check")
        assert "2,000" in panel.status.cget("text")
        assert panel.summary.item(panel.summary.get_children()[0], "values")[0] == "Half enrolled"
        assert "1,500 / 1,600" in panel.detail.cget("text") and "6 / 400" in panel.detail.cget("text")
        panel.show_rows("Photos")
        assert panel.summary.item("0", "values")[:2] == ("Mixed","On")
        assert "Verified" in panel.status.cget("text")
        panel.show_rows("Face size")
        assert "+7.5 ms" in panel.caption.cget("text")
        assert panel.summary.item("0", "values")[3:] == ("—", "0", "0", "not found")
        panel.summary.selection_set("1")
        panel.show_detail()
        assert "1 detected, 0 usable" in panel.detail.cget("text")
        assert "2 views" in panel.status.cget("text")
        panel.show_rows("Decision rules")
        assert "1,200" in panel.status.cget("text")
        (trial / "report.html").write_text("changed")
        panel.refresh()
        assert panel.folder is None and not panel.summary.get_children()
        assert "verification failed" in panel.status.cget("text")
        panel.destroy()
    from tabs.research import Calibration
    from dataclasses import asdict
    entries = {}
    for name, value in asdict(Policy()).items():
        entries[name] = ctk.CTkEntry(app)
        entries[name].insert(0, str(value))
    dialog = Calibration(app, entries, [(n/100,1,4,1,6) for n in range(1,100)], .6, (.6,1,8,2,10), ([.5]*10,.14,.25,18),
                         [(.50,3,8,2,10), (.53,1,8,2,10)])
    next(w for w in widgets(dialog) if isinstance(w, ctk.CTkButton)
         and w.cget("text") == "Preview candidate").invoke()
    assert round(dialog.slider.get()) == 53 and entries["match"].get() == "0.5"
    assert any(isinstance(w, ctk.CTkLabel) and "Calibrated 0.140" in w.cget("text")
               for w in widgets(dialog))
    app.update()
    next(w for w in widgets(dialog) if isinstance(w, ctk.CTkButton)
         and w.cget("text") == "Fewest false matches").invoke()
    assert round(dialog.slider.get()) == 64
    dialog.slider.cget("command")(99)
    assert dialog.apply_button.cget("state") == "disabled"
    assert any(isinstance(w, ctk.CTkLabel) and "Held out at 0.60" in w.cget("text")
               for w in widgets(dialog))
    dialog.slider.cget("command")(55)
    dialog.apply_button.invoke()
    assert entries["match"].get() == "0.55"
    for entry in entries.values():
        entry.destroy()
    key = sample(folder, 200)
    second = sample(folder, 10)
    app.history = History(folder)
    with patch.object(app.history, "sessions", side_effect=AssertionError("Loaded every session")), \
         patch("core.history.decode", side_effect=AssertionError("Unexpected face record read")):
        win = Insights(app, key)
        app.update()
        overview = win.box
        win.render("Coverage")
        app.update()
        def cell(name):
            return next(w for w in widgets(win.box) if isinstance(w, ctk.CTkButton)
                        and w.cget("text").startswith(name))
        def note_contains(words):
            return any(words in w.cget("text") for w in widgets(win.box) if isinstance(w, ctk.CTkLabel))
        assert "Low light 6/6" in cell("A1").cget("text")
        cell("A1").invoke()
        assert note_contains("Add light") and note_contains("Low light at A1")
        first_cell = cell("A1")
        previous = cell("Previous")
        forward = cell("First warning")
        reset = cell("Summary")
        assert previous.cget("state") == "disabled" and reset.cget("state") == "disabled"
        forward.invoke()
        assert note_contains("Point 1 at 09:00")
        forward.invoke()
        assert note_contains("Point 2 at 09:10")
        previous.invoke()
        assert note_contains("Point 1 at 09:00")
        for _ in range(5):
            forward.invoke()
        assert note_contains("Point 6 at 09:50") and forward.cget("state") == "disabled"
        reset.invoke()
        assert note_contains("6/6 usable") and not note_contains("Point 6 at")
        cell("C4").invoke()
        assert forward.cget("state") == "disabled"
        assert note_contains("C4   No faces")
        find(win.box, ctk.CTkOptionMenu).cget("command")("Camera 2")
        assert not note_contains("Low light at A1")
        assert note_contains("No regional breakdown") and forward.cget("state") == "disabled"
        assert cell("A1") is first_cell
        find(win.box, ctk.CTkOptionMenu).cget("command")("Camera 1")
        assert cell("A1") is first_cell and forward.cget("state") == "normal"
        win.render("Camera health")
        assert note_contains("1188 shared matches, 0 on one camera only")
        health = find(win.box, ttk.Treeview)
        health.selection_set(health.get_children()[0])
        app.update()
        assert any(isinstance(w, ctk.CTkLabel) and "Camera 3 repeated camera 1" in w.cget("text")
                   for w in widgets(win.box))
        win.render("Model")
        speeds = find(win.box, ttk.Treeview)
        assert speeds.item(speeds.get_children()[0], "values")[-2:] == ("—", "100.0")
        win.render("Trends")
        app.update()
        assert note_contains("198.0 counted students per view over 6 views")
        assert note_contains("Candidate similarity")
        assert any(isinstance(w, ctk.CTkProgressBar) for w in widgets(win.box))
        win.render("Compare")
        import csv
        path = folder / "fixture.csv"
        with path.open("w", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["session","student","actual"])
            writer.writerows((r[0], r[1], "Present") for r in win.rows)
        with patch("tabs.insights.filedialog.askopenfilename", return_value=str(path)):
            next(w for w in widgets(win.box) if isinstance(w, ctk.CTkButton)
                 and w.cget("text") == "Score completed CSV").invoke()
            app.update()
            assert sum(isinstance(w,ctk.CTkProgressBar) for w in widgets(win.box)) == 4
            assert note_contains("TP 198   FP 0   TN 0   FN 2")
            metrics = folder / "metrics.csv"
            with patch("tabs.insights.filedialog.asksaveasfilename", return_value=str(metrics)):
                cell("Save metrics").invoke()
            data = metrics.read_text()
            assert "1,adaptive,200,200,198,0,0,2," in data and "Student 001" not in data
        win.render("Overview")
        assert win.box is overview
        app.update()
    win.render("Camera health")
    filtered = find(win.box, ctk.CTkCheckBox)
    filtered.toggle()
    app.update()
    assert health.get_children() == ("6",) and not health.selection()
    health.selection_set("6")
    app.update()
    next(w for w in widgets(win.box) if isinstance(w, ctk.CTkButton) and
         w.cget("text") == "View evidence").invoke()
    app.update()
    assert win.nav.get() == "Timeline" and find(win.box, ttk.Treeview).selection() == ("5",)
    win.nav.set("Overview")
    win.render("Overview")
    app.update()
    roster = find(overview, ttk.Treeview)
    mode = find(overview, ctk.CTkOptionMenu)
    for status in ("Present (1–2 hits)", "Update changed", "All"):
        mode.set(status)
        mode.cget("command")(status)
        app.update()
        assert len(roster.get_children()) == (200 if status=="All" else 0)
    search = find(overview, ctk.CTkEntry)
    def press(key):
        target = app.focus_get()
        if target is None:
            # Windows can deactivate the rehearsal during a background read.
            # Restore only its previous focus, never guess the shortcut target.
            previous = win.focus_lastfor()
            assert previous is not None and previous.winfo_ismapped(), key
            previous.focus_force()
            wait_for(app, lambda: app.focus_get() == previous)
            target = previous
        target.event_generate(key)
        app.update()
        assert not errors, errors

    win.focus_force()
    app.update()
    press("<Control-f>")
    assert app.focus_get() == search._entry
    press("<Alt-Down>")
    assert mode.get() == "Needs review"
    press("<Alt-Up>")
    assert mode.get() == "All"
    search.insert(0, "198")
    search.focus_set()
    app.update()
    search.event_generate("<KeyRelease>", keysym="8")
    app.update()
    assert len(roster.get_children()) == 1
    roster.selection_set(roster.get_children()[0])
    app.update()
    def query(value):
        search.delete(0, "end")
        search.insert(0, value)
        search.event_generate("<KeyRelease>", keysym="8")
        app.update()
    query("19")
    assert roster.selection() == ("198",) and len(roster.get_children()) > 1
    with patch.object(roster, "set_children", side_effect=AssertionError("Redundant refresh")):
        query("19")
    search.event_generate("<Return>")
    app.update()
    assert win.nav.get() == "Overview"
    press("<Down>")
    assert app.focus_get() == roster and roster.focus() == "198"
    press("<Control-f>")
    query("197")
    assert not roster.selection()
    started_lookup = monotonic()
    query("=198 @a")
    assert roster.selection() == ("198",)
    search.event_generate("<Return>")
    app.update()
    assert win.nav.get() == "Timeline"
    preview = find(win.box, TimelinePreview)
    selector = find(win.box, ttk.Combobox)
    table = find(win.box, ttk.Treeview)
    assert selector.current() == 198 and table.selection() == ("5",)
    wait_for(app, lambda: preview.photo is not None)
    print(f"Lookup took {1000*(monotonic()-started_lookup):.0f} ms")
    assert preview.photo.width == 805 and preview.photo.getpixel((125, 90)) == (0, 234, 255)

    angle = next(w for w in widgets(win.box) if isinstance(w, ctk.CTkButton)
                 and w.cget("text") == "Other camera")
    def explains(fragment):
        return any(fragment in w.cget("text") for w in widgets(win.box) if isinstance(w, ctk.CTkLabel))
    assert table.item("5","values")[-1] == "199 / review"
    assert table.bbox("5")[3]+2 >= 44*scale
    assert explains("Checkpoint 3 · Camera 2 · Face 199")
    assert explains("below the match threshold")
    assert explains("No candidate passed the match checks")
    compare = next(w for w in widgets(win.box) if isinstance(w, ctk.CTkButton)
                   and "Compare with checkpoint 1" in w.cget("text"))
    assert compare.winfo_ismapped()
    compare.invoke()
    app.update()
    assert table.selection() == ("1",) and selector.current() == 198
    wait_for(app, lambda: preview.photo is not None and preview.photo.width == 801)
    assert "Return to checkpoint 3" in compare.cget("text")
    compare.invoke()
    app.update()
    assert table.selection() == ("5",) and selector.current() == 198
    wait_for(app, lambda: preview.photo is not None and preview.photo.width == 805)
    assert angle.winfo_ismapped()
    assert app.focus_get() == table and table.focus() == "5"
    for button in (angle, compare, win.nav, win.resume_button):
        assert button.winfo_height()+2 >= 44*scale, button
    press("<Key-a>")
    app.update()
    assert table.selection() == ("4",) and selector.current() == 198
    assert explains("does not establish absence")
    wait_for(app, lambda: preview.photo is not None and preview.photo.width == 804)
    angle.invoke()
    app.update()
    assert table.selection() == ("5",)
    selector.current(0)
    selector.event_generate("<<ComboboxSelected>>")
    app.update()
    assert any("Candidate views 12" in w.cget("text") and "Checkpoints 6" in w.cget("text")
               for w in widgets(win.box) if isinstance(w, ctk.CTkLabel))
    selector.current(198)
    selector.event_generate("<<ComboboxSelected>>")
    app.update()
    forward = next(w for w in widgets(win.box) if isinstance(w, ctk.CTkButton)
                   and w.cget("text") == "Next match")
    press("<Right>")
    assert table.selection() == ("7",) and table.focus() == "7"
    forward.invoke()
    app.update()
    assert table.selection() == ("5",)
    # Replace an active slow request with a different local photo.
    started, release = Event(), Event()
    def delayed(history, session, view, student):
        if view["position"] == 1:
            started.set()
            release.wait(5)
        return highlighted_picture(history, session, view, student)

    with patch("tabs.insights.highlighted_picture", delayed):
        table.selection_set("0")
        wait_for(app, started.is_set)
        table.selection_set("7")
        app.update()
        assert preview.photo is None
        release.set()
        wait_for(app, lambda: preview.photo is not None)
        assert preview.photo.width == 807
    marker = next(w for w in widgets(win.box) if isinstance(w, ctk.CTkButton)
                  and w.cget("text") == "Save place")
    assert marker.winfo_ismapped()
    original = app.history.paired(key)
    marker.invoke()
    assert app.history.review_place(key) == ("Student 198", 8)
    advance = next(w for w in widgets(win.box) if isinstance(w, ctk.CTkButton)
                   and w.cget("text") == "Next to check")
    press("<Key-n>")
    assert selector.current() == 199
    wait_for(app, lambda: preview.photo is not None and preview.photo.width == 800)
    assert forward.cget("state") == "disabled"
    assert preview.photo.getpixel((125, 90)) != (0, 234, 255)
    advance.invoke()
    app.update()
    assert selector.current() == 198 and table.selection() == ("5",)
    press("<Key-n>")
    assert selector.current() == 199
    press("<BackSpace>")
    assert win.page == "Overview" and app.focus_get() == roster
    assert not preview.winfo_exists() and preview.photo is None
    assert roster.selection() == ("198",) and search.get() == "=198 @a"
    press("<Control-f>")
    query("")
    press("<Down>")
    press("<Return>")
    press("<Key-n>")
    press("<BackSpace>")
    assert roster.selection() == ("199",) and roster.focus() == "199"
    win.render("Timeline")
    win.switch()
    app.update()
    picker = app.grab_current()
    picker.status.set("Saved place")
    picker.refresh()
    assert picker.keys == [key]
    picker.status.set("All lectures")
    picker.query.set("no such lecture")
    picker.open_selected()
    assert not picker.keys and win.key == key
    picker.query.set("#" + second[-6:])
    picker.open_selected()
    assert app.grab_current() == win
    app.update()
    assert win.key == second and len(find(win.box, ttk.Treeview).get_children()) == 10
    filter_menu = find(win.box, ctk.CTkOptionMenu)
    filter_menu.set("Review (1 hit)")
    filter_menu.cget("command")("Review (1 hit)")
    assert find(win.box, ttk.Treeview).get_children() == ("9",)
    assert win.resume_button.cget("state") == "disabled"
    win.destroy()
    app.history = History(folder)
    win = Insights(app, key)
    app.update()
    assert win.nav.get() == "Overview" and win.resume_button.cget("state") == "normal"
    win.resume_button.invoke()
    app.update()
    preview = find(win.box, TimelinePreview)
    wait_for(app, lambda: preview.photo is not None)
    assert find(win.box, ttk.Combobox).current() == 198
    assert find(win.box, ttk.Treeview).selection() == ("7",)
    assert preview.photo.width == 807
    clear = next(w for w in widgets(win.box) if isinstance(w, ctk.CTkButton)
                 and w.cget("text") == "Clear saved place")
    clear.invoke()
    assert app.history.review_place(key) is None
    assert app.history.paired(key) == original
    views = app.history.views(key)
    views[1]["faces"] = None
    win.render("Timeline", resume=(views, 1))
    app.update()
    angle = next(w for w in widgets(win.box) if isinstance(w, ctk.CTkButton)
                 and w.cget("text") == "Other camera")
    assert angle.cget("state") == "disabled"
    angle.invoke()
    assert find(win.box, ttk.Treeview).selection() == ("0",)
    win.render("Timeline", resume=(views[::2], 1))
    app.update()
    assert not any(w.winfo_ismapped() and w.cget("text") == "Other camera"
                   for w in widgets(win.box) if isinstance(w, ctk.CTkButton))
    with app.history.connect() as db:
        db.execute("UPDATE lectures SET recorded=? WHERE id=?", ("2000-01-01T00:00:00",key))
    with patch("tabs.insights.evidence_picture",side_effect=AssertionError("Expired photo decoded")):
        win.render("Timeline")
        app.update()
        assert explains("15-day evidence period") and explains("does not establish absence")
        assert not any(isinstance(w, TimelinePreview) for w in widgets(win.box))
        assert app.history.paired(key) == original
    win.destroy()


if __name__ == "__main__":
    app = ctk.CTk()
    errors = []
    app.report_callback_exception = lambda cls, value, tb: errors.append(value)
    try:
        ctk.set_appearance_mode("Light")
        scale = float(sys.argv[1]) if len(sys.argv)>1 else app._get_window_scaling()
        factor = scale / app._get_window_scaling()
        ctk.set_window_scaling(factor)
        ctk.set_widget_scaling(factor)
        ui.setup(app)
        app.update()
        with TemporaryDirectory() as folder:
            check(app, Path(folder)/"reports")
        assert not errors, errors
        print("Saved review passed with 200 students, 12 views, rapid changes and lecture switching")
    finally:
        app.destroy()
