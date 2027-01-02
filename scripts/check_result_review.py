"""Offline faculty review rehearsal. Generated colors only, no camera or database."""
from io import BytesIO
from pathlib import Path
import sys
from statistics import median
from time import perf_counter
from types import SimpleNamespace
from PIL import Image
import customtkinter as ctk

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from core.attendance import Capture, Detection, Lecture, Policy
from core.capture_schedule import CaptureSchedule
from tabs.result_review import ResultReview
import ui


def jpeg():
    buffer = BytesIO()
    image = Image.new("RGB", (3840, 2160), "#B7E2CB")
    image.paste("#202020", (900, 500, 1120, 780))
    image.save(buffer, "JPEG")
    return buffer.getvalue()


def check(app):
    keys = tuple(f"item-{i}" for i in range(200))
    lecture = Lecture("Trial", keys, Policy(), "09:00")
    lecture.labels = {keys[0]: "A / 001   Example", keys[1]: "B / 001   Example"}
    plan = CaptureSchedule(0, 3600, 600)
    first = plan.record_attempt(1)
    third = plan.record_attempt(1210)
    data = jpeg()
    candidate = Detection((900, 500, 1120, 780), keys[0], .48, "review")
    other = Detection((500, 200, 650, 340), None, 0, "unknown")
    lecture.captures = [
        Capture("09:00", [other, candidate], data, 1, 1, first),
        Capture("09:00", [candidate], data, 2, 1, first),
        Capture("09:20", [], data, 1, 2, third),
        Capture("09:20", [], b"unreadable", 2, 2, third),
    ]
    lecture.captures[2].detections.append(Detection((1,2,10,16), keys[2], .82, "strong"))
    lecture.captures[2].detections.append(Detection((1,2,10,16), keys[3], .73, "roster conflict"))
    lecture.captures[2].detections.append(Detection((1,2,10,16), keys[4], .53, "weak support"))
    before = lecture.results()
    panel = ResultReview(app, lecture, before, "Report saved locally.", None)
    panel.geometry("650x500")
    app.update()
    assert panel.cover.winfo_ismapped() and not panel.table.winfo_ismapped()
    panel.check_cases.invoke()
    app.update()
    assert panel.mode.get() == "To check" and len(panel.visible) == 199
    assert panel.table.selection() == ("0",)
    panel.search.insert(0, "unlisted")
    panel.refresh()
    app.update()
    assert panel.empty.winfo_ismapped() and not panel.visible
    panel.hide()
    panel.full_roster()
    app.update()
    assert not panel.empty.winfo_ismapped() and len(panel.visible) == 200
    # Measure filter work only. Exclude the first pass and avoid a timing gate.
    timings = []
    for _ in range(21):
        start = perf_counter()
        for query in ("item-1", "item-12", "item-123", "item-12", "item-1", ""):
            panel.search.delete(0, "end")
            panel.search.insert(0, query)
            panel.refresh()
        timings.append(1000*(perf_counter()-start))
    assert len(panel.table.get_children()) == len(keys)
    print(f"Six result filters, median of 20 runs {median(timings[1:]):.2f} ms")
    panel.mode.set("Check present")
    panel.refresh()
    assert panel.visible == [keys[2]]
    panel.mode.set("Weak support")
    panel.refresh()
    assert panel.visible == [keys[4]]
    panel.mode.set("Roster conflict")
    panel.refresh()
    assert panel.visible == [keys[3]]
    panel.mode.set("Present (1–2 hits)")
    panel.refresh()
    assert panel.visible == [keys[2]]
    panel.mode.set("All")
    panel.search.insert(0, "=001")
    panel.open_unique()
    assert len(panel.visible) == 2 and not panel.table.selection()
    def press(sequence):
        panel.focus_get().event_generate(sequence)
        app.update()
        assert not errors, errors

    panel.focus_force()
    panel.search.focus_set()
    app.update()
    press("<Alt-Down>")
    assert panel.mode.get() == "To check" and panel.focus_get() == panel.search._entry
    press("<Alt-Up>")
    assert panel.mode.get() == "All"
    press("<Down>")
    assert panel.focus_get() == panel.table and panel.table.selection() == ("0",)
    press("<Return>")
    assert panel.viewer.winfo_ismapped()
    assert panel.hint.winfo_width()+2 >= panel.hint.winfo_reqwidth()
    for button in (panel.back, panel.advance, panel.scope, panel.previous, panel.next,
                   *panel.zoom_tools.winfo_children()):
        assert button.winfo_ismapped() and button.winfo_height()+2 >= 44*scale, button
        assert button.winfo_width()+2 >= button.winfo_reqwidth(), button
    assert "Case 1 of 2" in panel.name.cget("text")
    original = panel.image_area.photo
    assert panel.light.winfo_ismapped()
    panel.light.invoke()
    center = tuple(x//2 for x in original.size)
    assert panel.image_area.photo.getpixel(center)[0] > original.getpixel(center)[0]
    panel.light.invoke()
    assert panel.image_area.photo is original
    press("<Key-n>")
    assert panel.original_crop is None
    assert panel.key == keys[1]
    press("<Key-a>")
    assert panel.image_area.photo is not None
    panel.image_area.magnify(2)
    photo = panel.image_area.photo
    press("<Left>")
    assert panel.image_area.photo is photo and panel.image_area.zoom == 2
    press("<BackSpace>")
    assert panel.focus_get() == panel.table and panel.table.selection() == ("1",)
    press("<Control-f>")
    assert panel.focus_get() == panel.search._entry
    press("<Down>")
    press("<Up>")
    press("<Return>")
    assert panel.key == keys[0]
    assert panel.advance.winfo_ismapped()
    panel.advance.invoke()
    assert panel.key == keys[1] and panel.image_area.photo is None
    panel.advance.invoke()
    assert panel.key == keys[0] and panel.index == 0
    panel.reveal()
    panel.search.insert("end", " @a")
    panel.open_unique()
    app.update()
    assert panel.advance.cget("state") == "disabled"
    assert panel.key == keys[0] and "Face 2" in panel.note.cget("text")
    panel.reveal()
    panel.search.delete(0,"end")
    panel.search.insert(0, "001")
    panel.refresh()
    assert len(panel.visible) == 2
    panel.mode.set("Review")
    panel.refresh()
    assert panel.visible == [keys[0]]
    panel.table.selection_set(panel.table.get_children()[0])
    panel.open_evidence()
    app.update()
    assert "Face 2" in panel.note.cget("text")
    panel.navigate(1)
    assert "Camera 2" in panel.note.cget("text") and "Face 1" in panel.note.cget("text")
    panel.reveal()
    panel.mode.set("Not detected")
    panel.refresh()
    assert panel.visible == [keys[1]]
    assert panel.table.get_children() == ("1",)
    panel.table.selection_set(panel.table.get_children()[0])
    panel.open_evidence()
    app.update()
    canvas = panel.image_area
    assert canvas.photo is None and canvas.rendered is None
    panel.change_scope("All photos")
    app.update()
    assert canvas.photo.size == (3840, 2160)
    canvas.magnify(100)
    app.update()
    assert canvas.zoom == 16
    canvas.start_drag(SimpleNamespace(x=0, y=0))
    canvas.drag(SimpleNamespace(x=-100000, y=-100000))
    app.update()
    assert 3500 < canvas.cx < 3840 and 1900 < canvas.cy < 2160
    assert canvas.rendered.width() <= canvas.winfo_width()
    assert canvas.rendered.height() <= canvas.winfo_height()
    canvas.fit()
    app.update()
    assert canvas.zoom == 1 and canvas.cx == 1920
    panel.step(3)
    app.update()
    assert canvas.photo is None and canvas.rendered is None
    assert "unavailable" in canvas.itemcget(canvas.message, "text")
    assert all(b.cget("state") == "disabled" for b in panel.zoom_tools.winfo_children())
    panel.step(-1)
    app.update()
    assert canvas.photo is not None
    assert all(b.cget("state") == "normal" for b in panel.zoom_tools.winfo_children())
    panel.event_generate("<Escape>")
    app.update()
    assert panel.cover.winfo_ismapped() and not panel.viewer.winfo_ismapped()
    assert canvas.photo is None and canvas.rendered is None
    for shortcut in ("<Control-f>", "<Key-n>", "<Key-a>", "<BackSpace>", "<Right>"):
        press(shortcut)
        assert panel.cover.winfo_ismapped() and canvas.photo is None
    assert lecture.results() == before
    panel.destroy()

    lecture.guarded_timing = True
    candidate.decision, candidate.score = "strong", .72
    panel = ResultReview(app, lecture, lecture.results(), "Report saved locally.", None)
    panel.open_filter("Review (1 hit)")
    app.update()
    assert panel.visible == [keys[0]]
    panel.focus_row()
    panel.open_evidence()
    assert "0.75" in panel.name.cget("text")
    panel.destroy()
    lecture.guarded_timing = False

    # A corrupt timestamp must warn on the privacy cover without exposing the roster.
    lecture.paired_timing = True
    lecture.captures[1].metrics = dict(first, elapsed_s=0)
    panel = ResultReview(app, lecture, lecture.results(), "Report saved locally.", None)
    app.update()
    labels = [child.cget("text") for child in panel.cover.winfo_children()
              if isinstance(child, ctk.CTkLabel)]
    assert any("conflicting capture times" in label for label in labels)
    assert not panel.table.winfo_ismapped() and all("Example" not in label for label in labels)
    panel.destroy()


app = ctk.CTk()
errors = []
app.report_callback_exception = lambda cls, value, tb: errors.append(value)
try:
    ctk.set_appearance_mode("Light")
    scale = float(sys.argv[1]) if len(sys.argv) > 1 else app._get_window_scaling()
    factor = scale / app._get_window_scaling()
    ctk.set_window_scaling(factor)
    ctk.set_widget_scaling(factor)
    ui.setup(app)
    app.update()
    check(app)
    assert not errors, errors
    print("Faculty review passed with 200 students, two cameras, 4K zoom, damaged evidence and privacy checks")
finally:
    app.destroy()
