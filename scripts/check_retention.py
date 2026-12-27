"""Exercise retention with an isolated database, including database-only expiry."""
from datetime import datetime, timedelta
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

import customtkinter as ctk

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import ui
from core.history import History
from tabs.cleanup_tab import CleanupTab


def check(app, folder, scale):
    app.history = History(folder)
    app.update()
    factor = scale / app._get_window_scaling()
    ctk.set_window_scaling(factor)
    ctk.set_widget_scaling(factor)
    app.minsize(740, 560)
    app.maxsize(740, 560)
    app.geometry("740x560")
    ui.setup(app)

    def refresh():
        for child in app.winfo_children():
            child.destroy()
        tab.render(app)
        app.update()

    app.show_cleanup = refresh
    tab = CleanupTab(app)
    refresh()
    assert tab.remove.cget("state") == "disabled"
    old = (datetime.now()-timedelta(days=16)).isoformat()
    with app.history.connect() as db:
        db.execute("INSERT INTO drafts VALUES('practice',?,?)", (old, b"header"))
    tab.refresh.invoke()
    assert tab.remove.cget("state") == "normal" and len(tab.preview.drafts) == 1
    assert not tab.preview.files
    for button in (tab.remove, tab.refresh):
        assert button.winfo_ismapped() and button.winfo_height()+2 >= 44*scale
        assert button.winfo_width()+2 >= button.winfo_reqwidth()
    with patch("tabs.cleanup_tab.messagebox.askyesno", return_value=False) as ask:
        tab.remove.invoke()
        assert ask.call_args.kwargs["default"] == "no"
        assert "Interrupted lectures" in ask.call_args.args[1]
        assert app.history.retention_preview().has_items

    with app.history.connect() as db:
        db.execute("INSERT INTO drafts VALUES('another',?,?)", (old, b"header"))
    with patch("tabs.cleanup_tab.messagebox.askyesno", return_value=True), \
         patch("tabs.cleanup_tab.messagebox.showwarning") as warning, \
         patch("tabs.cleanup_tab.messagebox.showinfo") as info:
        tab.remove.invoke()
        assert warning.called and not info.called and len(tab.preview.drafts) == 2
        tab.remove.invoke()
        assert info.called and not app.history.retention_preview().has_items
        assert tab.remove.cget("state") == "disabled"


if __name__ == "__main__":
    root = ctk.CTk()
    errors = []
    root.report_callback_exception = lambda cls, error, tb: errors.append(error)
    try:
        ctk.set_appearance_mode("Light")
        scale = float(sys.argv[1]) if len(sys.argv) > 1 else root._get_window_scaling()
        with TemporaryDirectory() as work:
            check(root, Path(work)/"reports", scale)
        assert not errors, errors
        print(f"Retention preview, cancellation and stale confirmation passed at {scale:.0%}")
    finally:
        root.destroy()
