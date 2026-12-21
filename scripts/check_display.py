"""Exercise the actual display with synthetic lecture states, without camera access."""
import sys
from pathlib import Path
import customtkinter as ctk

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import ui
from tabs.display_preview import DisplayPreview, SAMPLES
from tabs.lecture_clock import LectureClock, clock_text


def check(clock):
    clock.update_idletasks()
    w, h = clock.winfo_width(), clock.winfo_height()
    items = clock.find_all()
    assert len(items) == 4
    bottom = 0
    for item in items:
        x, y, right, end = clock.bbox(item)
        assert 0 <= x < right <= w and bottom <= y < end <= h, (
            w, h, clock.state_key, clock.bbox(item), bottom)
        bottom = end


app = ctk.CTk()
ctk.set_appearance_mode("Light")
ui.setup(app)
app.geometry("850x530")
app.update()
try:
    preview = DisplayPreview(app)
    preview.update()
    for ratio, expected in (("4:3", 4/3), ("16:9", 16/9)):
        preview.ratio.set(ratio)
        preview.resize()
        for name in SAMPLES:
            preview.show_sample(name)
            check(preview.clock)
            assert abs(preview.clock.winfo_width()/preview.clock.winfo_height()-expected) < .02
    preview.destroy()
    clock = LectureClock(app)
    sizes = [(320, 180), (430, 270), (640, 360), (800, 600), (960, 540)]
    cases = [*SAMPLES.values(), (1440, 0, 86399, False, 3, 3)]
    for width, height in sizes:
        clock.place(x=0, y=0, width=width, height=height)
        app.update()
        for duration, elapsed, waiting, busy, online, total in cases:
            clock.display(*clock_text(duration, elapsed, waiting, busy), online, total)
            check(clock)
    initial = clock.find_all()
    for second in range(3600):
        clock.display(*clock_text(60, second, 600-second%600, False), 2, 2)
    check(clock)
    assert clock.find_all() == initial
    assert clock.itemcget(initial[1], "text") == "00:01"
    assert clock.itemcget(initial[2], "text") == "No more scheduled captures"
    assert clock.itemcget(initial[3], "text") == "2 of 2 cameras connected"
    print("Both preview ratios, 35 layouts and 3,600 ticks with four stable text items passed")
finally:
    app.destroy()
