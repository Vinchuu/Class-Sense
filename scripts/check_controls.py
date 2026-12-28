"""Exercise scaled menus and nested keyboard prompts on Windows without a register."""
from pathlib import Path
import sys
import customtkinter as ctk

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import ui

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
    ctk.set_widget_scaling(1)
    root.grab_set()
    def respond(key):
        window = root.grab_current()
        try:
            assert isinstance(window, ctk.CTkToplevel)
            import win32gui, win32con
            handle = win32gui.GetParent(window.winfo_id()) or window.winfo_id()
            assert window._iconbitmap_method_called
            assert win32gui.SendMessage(handle, win32con.WM_GETICON, 1, 0)
            entry = next(w for w in window.winfo_children() if isinstance(w, ctk.CTkEntry))
            entry._entry.focus_force()
            root.update()
            entry._entry.event_generate(key)
        except Exception:
            if window and window != root:
                window.destroy()
            raise

    for key, result in [("<Return>", "2026-12"), ("<Escape>", None)]:
        root.after(400, respond, key)
        value = ui.ask_text("Test", "Month", parent=root, initialvalue="2026-12")
        assert not errors, errors
        assert value == result and root.grab_current() == root
    print("Menu bounds at 100/125/150/200%, Windows icon, Return, Escape and grab restoration passed")
finally:
    root.destroy()
