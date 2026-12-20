from tkinter import messagebox
import customtkinter as ctk
from ui import heading


class CleanupTab:
    def __init__(self, app):
        self.app = app

    def render(self, container):
        panel = ctk.CTkFrame(container, fg_color="#FFFEF9")
        panel.pack(fill="x", padx=24, pady=24)
        heading(panel,"Evidence retention").pack(
            anchor="w", padx=20, pady=16)
        ctk.CTkLabel(panel, text="The app removes local lecture documents containing photographs, "
                     "individual timeline details, scores and interrupted lecture backups after 15 days. It checks on startup and daily while running. "
                     "Text summaries, history and emailed copies remain. Deleted profiles and register backups expire after seven days when the app runs. Active and past semester registers are retained.",
                     wraplength=600, justify="left").pack(anchor="w", padx=20)
        files = list(self.app.history.expired())
        size = sum(path.stat().st_size for path in files) / (1024 * 1024)
        ctk.CTkLabel(panel, text=f"{len(files)} expired files   /   {size:.2f} MB").pack(
            anchor="w", padx=20, pady=15)
        ctk.CTkButton(panel, text="Remove expired evidence", command=self.run_cleanup,
                      state="normal" if files else "disabled").pack(anchor="w", padx=20, pady=(0, 20))

    def run_cleanup(self):
        if messagebox.askyesno("Cleanup", "Remove expired local evidence files?"):
            removed, failed = self.app.history.purge()
            messagebox.showinfo("Cleanup", f"{removed} files removed. {len(failed)} failed.")
            self.app.show_cleanup()
