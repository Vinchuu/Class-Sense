"""Exercise scaled menus and nested keyboard prompts on Windows without a register."""
from pathlib import Path
from time import monotonic
from unittest.mock import patch
import sys
import customtkinter as ctk

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import ui
from tabs.region_map import RegionMap

root = ctk.CTk()
ui.setup(root)
errors = []
root.report_callback_exception = lambda kind, value, tb: errors.append(value)
try:
    for scale in (1, 1.25, 1.5, 2):
        ctk.set_widget_scaling(scale / root._get_window_scaling())
        menu = ui.OptionMenu(root, values=["First", "Second"], height=44)
        menu.pack()
        root.update()
        for state in ("normal", "disabled"):
            menu.configure(state=state)
            root.update()
            canvas = menu._canvas
            assert len(canvas.find_withtag("classsense_arrow")) == 1
            left, top, right, bottom = canvas.bbox("classsense_arrow")
            assert 0 < left < right < canvas.winfo_width()
            assert 0 < top < bottom < canvas.winfo_height()
            assert canvas.itemcget("dropdown_arrow", "state") == "hidden"


        menu.destroy()
        root.geometry("480x550")
        parent = ctk.CTkFrame(root, width=220, height=310)
        parent.pack()
        parent.pack_propagate(False)
        panel = RegionMap(parent, {"A1":{"seen":1,"usable":1}, "C4":{"seen":4,"small":3,"usable":1}},
                          previous={"A1":{"seen":1,"dark":1}, "B3":{"seen":2,"usable":1}})
        root.update()
        assert panel.selected == 11 and "too small" in panel.detail.cget("text")
        assert len(panel.find_all()) == 24
        for i, item in enumerate(panel.find_all()[1::2]):
            x, y, right, bottom = panel.bbox(item)
            assert i%4*panel.winfo_width()/4 <= x < right <= (i%4+1)*panel.winfo_width()/4
            assert i//4*panel.winfo_height()/3 <= y < bottom <= (i//4+1)*panel.winfo_height()/3
        original_items = panel.find_all()
        panel.event_generate("<Button-1>", x=12, y=12)
        root.update()
        assert panel.selected == 0 and "1/1 usable" in panel.detail.cget("text")
        assert "low light 1 → 0" in panel.change.cget("text")
        panel.focus_force()
        root.update()
        panel.event_generate("<Right>")
        root.update()
        assert panel.selected == 1 and "No faces" in panel.detail.cget("text")
        for expected in (11, 6, 11):
            panel.event_generate("<Key-n>")
            root.update()
            assert panel.selected == expected
            if expected == 6:
                assert "Previously 2 detected" in panel.change.cget("text")
        assert panel.find_all() == original_items
        parent.destroy()
    ctk.set_widget_scaling(1)
    root.grab_set()
    def exercise_prompt(window):
        # Attach the rehearsal only once the dialog has established its grab.
        deadline = monotonic()+10

        def respond():
            if not window.winfo_exists():
                return
            try:
                assert monotonic() < deadline, f"Prompt did not handle {key}"
                if not window.winfo_viewable():
                    window.after(50, respond)
                    return
                assert root.grab_current() == window
                import win32gui, win32con
                handle = win32gui.GetParent(window.winfo_id()) or window.winfo_id()
                assert window._iconbitmap_method_called
                assert win32gui.SendMessage(handle, win32con.WM_GETICON, 1, 0)
                entry = next(w for w in window.winfo_children() if isinstance(w, ctk.CTkEntry))
                if root.focus_get() != entry._entry:
                    entry._entry.focus_force()
                else:
                    entry._entry.event_generate(key)
                if window.winfo_exists():
                    window.after(80, respond)
            except Exception:
                if window.winfo_exists():
                    window.destroy()
                raise

        window.after(300, respond)
        wait_window(window)

    wait_window = root.wait_window
    for key, result in [("<Return>", "2026-12"), ("<Escape>", None)]:
        with patch.object(root, "wait_window", exercise_prompt):
            value = ui.ask_text("Test", "Month", parent=root, initialvalue="2026-12")
        assert not errors, errors
        assert value == result and root.grab_current() == root
    print("Region maps and menu bounds at 100/125/150/200%, Windows icon, Return, Escape and grab restoration passed")
finally:
    root.destroy()
