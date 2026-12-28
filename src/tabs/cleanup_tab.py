"""Preview and confirm local evidence expiry separately from register care."""
from datetime import datetime
import sqlite3
from tkinter import messagebox

import customtkinter as ctk

from core.retention import PreviewChanged
from ui import ACCENT, INK, MUTED, SOFT, SURFACE, font, heading, keyboard_target, quiet


class CleanupTab:
    def __init__(self, app):
        self.app = app

    def render(self, container):
        panel = ctk.CTkFrame(container, fg_color=SURFACE, corner_radius=18)
        panel.pack(fill="both", expand=True, padx=20, pady=18)
        top = ctk.CTkFrame(panel, fg_color="transparent")
        top.pack(fill="x", padx=20, pady=(14, 6))
        heading(top, "Evidence retention").pack(side="left")
        self.refresh = keyboard_target(quiet(top, "Refresh", self.app.show_cleanup, width=98, height=44))
        self.refresh.pack(side="right")

        def note(text, bold=False):
            ctk.CTkLabel(panel, text=text, anchor="w", justify="left", wraplength=615,
                         font=font(14, bold), text_color=INK if bold else MUTED).pack(
                             fill="x", padx=22, pady=4)

        self.preview = None
        try:
            self.preview = self.app.history.retention_preview()
        except (OSError, sqlite3.Error):
            note("Could not check local evidence. Check folder access and refresh.", True)
            return
        plan = self.preview
        cutoff = datetime.fromisoformat(plan.cutoff).astimezone().strftime("%d %b %Y at %H:%M")
        note(f"Older than 15 days   ·   Recorded before {cutoff}", True)
        grid = ctk.CTkFrame(panel, fg_color=SOFT, corner_radius=14)
        grid.pack(fill="x", padx=20, pady=7)
        for col in (0, 2):
            grid.columnconfigure(col, weight=1, uniform="labels")
        for i, (label, count) in enumerate(plan.counts):
            row, col = i % 3, 2 * (i // 3)
            ctk.CTkLabel(grid, text=label, font=font(14), text_color=INK).grid(
                row=row, column=col, sticky="w", padx=14, pady=6)
            ctk.CTkLabel(grid, text=f"{count:,}", font=font(16, True), text_color=ACCENT).grid(
                row=row, column=col+1, sticky="e", padx=14)
        size = sum(item.size for item in plan.files) / (1024 * 1024)
        note(f"Documents and scores only   ·   {size:.2f} MiB" if plan.has_items else
             "No expired evidence to remove.", True)
        note("ClassSense checks at startup and daily while running. Attendance history, text summaries, "
             "emailed copies and semester registers remain.")
        note("Deleted profiles and register backups follow a separate seven-day schedule.")
        self.remove = keyboard_target(ctk.CTkButton(
            panel, text="Remove expired evidence", height=44, font=font(14, True),
            command=self.run_cleanup, state="normal" if plan.has_items else "disabled"))
        self.remove.pack(side="bottom", anchor="e", padx=20, pady=14)

    def run_cleanup(self):
        plan = self.preview
        if not plan or not plan.has_items:
            return
        details = "\n".join(f"{label}   ·   {count:,}" for label, count in plan.counts if count)
        if not messagebox.askyesno("Remove expired evidence?",
                f"{details}\n\nThis permanently removes the listed local evidence. Attendance history stays.",
                parent=self.app, default="no", icon="warning"):
            return
        from ui import maintenance_job
        self.remove.configure(state="disabled")

        def error(exc):
            if isinstance(exc, PreviewChanged):
                messagebox.showwarning("Review updated evidence", str(exc), parent=self.app)
            else:
                messagebox.showerror("Cleanup failed", str(exc), parent=self.app)
            if self.remove.winfo_exists():
                self.app.show_cleanup()

        def finished(result):
            removed, failed = result
            if failed:
                messagebox.showwarning("Cleanup incomplete",
                    f"Removed {removed} files. {len(failed)} files changed or were locked. "
                    "Close open files and retry cleanup.", parent=self.app)
            else:
                messagebox.showinfo("Cleanup complete",
                    f"Removed the listed local evidence, including {removed} files.", parent=self.app)
            if self.remove.winfo_exists():
                self.app.show_cleanup()

        def purge():
            return self.app.history.purge(confirmed=plan)

        if hasattr(self.app, "maintenance"):
            maintenance_job(self.app, purge, finished, error)
        else:
            try:
                finished(purge())
            except (PreviewChanged, OSError, sqlite3.Error) as exc:
                error(exc)
