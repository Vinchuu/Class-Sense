"""Browse saved exports with a stable file selection across filtered views."""
import logging
import os
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from stat import S_ISREG
from tkinter import messagebox, ttk

import customtkinter as ctk

from config import REPORTS_DIR, THEME_COLORS
from ui import ACCENT, MUTED, font, heading, keyboard_target, quiet

logger = logging.getLogger(__name__)
RANGES = {"All dates": "all", "Last 7 days": "week", "This month": "month"}
FORMATS = ("All files", "DOCX", "CSV", "TXT")


@dataclass(frozen=True)
class Export:
    path: Path
    modified: int
    size: int
    identity: int

    @classmethod
    def read(cls, path):
        if path.name.startswith("~$") or path.suffix.upper()[1:] not in FORMATS[1:]:
            return None
        info = path.lstat()
        if not S_ISREG(info.st_mode):
            return None
        return cls(path, info.st_mtime_ns, info.st_size, info.st_ino)

    def unchanged(self):
        try:
            return self == Export.read(self.path)
        except OSError:
            return False


def exports(folder):
    folder.mkdir(exist_ok=True, parents=True)
    files = []
    for path in folder.iterdir():
        try:
            item = Export.read(path)
        except OSError:
            continue
        if item:
            files.append(item)
    return sorted(files, key=lambda item: (item.modified, item.path.name), reverse=True)


class ReportsTab:
    def __init__(self, app):
        self.app = app
        self.period = "all"
        self.search = None
        app.bind("<Control-f>", self.find, add="+")
        app.bind("<F5>", self.reload, add="+")

    def reload(self, event=None):
        if not self.search or not self.search.winfo_exists() or not self.search.winfo_ismapped() or self.app.grab_current():
            return
        query, kind = self.search.get(), self.formats.get()
        self.app.show_reports()
        self.formats.set(kind)
        self.search.insert(0, query)
        self.refresh()
        self.search.focus_set()
        return "break"

    def find(self, event):
        if self.search and self.search.winfo_exists() and self.search.winfo_ismapped() and not self.app.grab_current():
            self.search.focus_set()
            self.search.select_range(0, "end")
            return "break"

    def render(self, container):
        layout = ctk.CTkFrame(container, fg_color="transparent")
        layout.pack(fill="both", expand=True, padx=22, pady=20)
        header = ctk.CTkFrame(layout, fg_color="transparent")
        header.pack(fill="x", pady=(0, 12))
        heading(header, "Reports").pack(side="left")
        self.summary = summary = quiet(header, "Monthly summary", self.generate_monthly_summary, height=44, width=165)
        keyboard_target(summary).pack(side="right")
        reload_button = quiet(header, "Refresh", self.reload, width=90, height=44)
        keyboard_target(reload_button).pack(side="right", padx=8)
        count = ctk.CTkLabel(header, text="", text_color=MUTED)
        count.pack(side="left", padx=12)
        tools = ctk.CTkFrame(layout, fg_color="transparent")
        tools.pack(fill="x", pady=(0, 10))
        self.dates = ctk.CTkSegmentedButton(tools, values=list(RANGES), height=44,
                                             command=lambda value: self.change_range(value))
        self.dates.set(next(name for name, key in RANGES.items() if key == self.period))
        self.dates.pack(side="left")
        self.formats = ctk.CTkSegmentedButton(tools, values=list(FORMATS), height=44,
                                               command=lambda value: self.refresh())
        self.formats.set(FORMATS[0])
        self.formats.pack(side="right")
        ctk.CTkLabel(layout, text="Only top-level exports are listed. Technical CSVs stay in the scores folder.",
                     text_color=MUTED, anchor="w").pack(side="bottom", fill="x")
        filters = ctk.CTkFrame(layout, fg_color="transparent")
        filters.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(filters, text="Find subject, date or file", text_color=MUTED).pack(side="left", padx=(0,10))
        query = ctk.StringVar(master=filters)
        self.search = ctk.CTkEntry(filters, textvariable=query, height=44)
        self.search.pack(side="left", fill="x", expand=True)
        keyboard_target(quiet(filters, "Clear", self.clear, width=80, height=44)).pack(side="right", padx=(8,0))
        actions = ctk.CTkFrame(layout, fg_color="transparent")
        actions.pack(side="bottom", fill="x", pady=(8, 0))
        self.detail = ctk.CTkLabel(layout, text="", anchor="w", justify="left", wraplength=620, text_color=MUTED)
        self.detail.pack(side="bottom", fill="x", pady=(6,0))
        body = ctk.CTkFrame(layout, fg_color="#F1F3EB", corner_radius=15)
        body.pack(fill="both", expand=True)
        scale = body._get_widget_scaling()
        ttk.Style(body).configure("Reports.Treeview", rowheight=round(44*scale))
        self.table = table = ttk.Treeview(body, columns=("Report", "Type", "Modified"), show="headings",
                                          style="Reports.Treeview", selectmode="browse", height=3)
        for label, width in (("Report", 340), ("Type", 68), ("Modified", 168)):
            table.heading(label, text=label, anchor="w")
            table.column(label, width=round(width*scale), stretch=label=="Report")
        scroll = ctk.CTkScrollbar(body, width=13, command=table.yview)
        table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y", pady=9)
        table.pack(fill="both", expand=True, padx=(10,0), pady=9)
        self.files = exports(REPORTS_DIR)
        index = []
        for i, item in enumerate(self.files):
            path = item.path
            stamp = datetime.fromtimestamp(item.modified / 1e9)
            date = stamp.strftime("%d %b %Y %H:%M")
            kind = path.suffix[1:].upper()
            table.insert("", "end", iid=str(i), values=(path.stem, kind, date))
            index.append((str(i), stamp.date(), kind, f"{path.name} {date} {stamp.date()}".casefold()))

        self.open_button = keyboard_target(ctk.CTkButton(actions, text="Open report", height=44, font=font(14,True),
                                          text_color_disabled=MUTED, command=self.open_report))
        self.open_button.pack(side="right")
        def danger(text, command):
            button = ctk.CTkButton(actions, text=text, fg_color="transparent", hover_color="#FCE6DF",
                                   text_color=THEME_COLORS["danger"], height=44, command=command)
            keyboard_target(button).pack(side="left", padx=(0, 20))
            return button
        self.remove_all = danger("Delete all listed", self.delete_all_reports)
        self.remove_all.configure(text_color="#912D25", border_width=1, border_color="#DAB9AE")
        self.remove = danger("Delete selected", self.delete_report)
        last = None

        def refresh(*_):
            nonlocal last
            terms = tuple(query.get().casefold().split())
            kind = self.formats.get()
            today = datetime.now().date()
            state = terms, kind, self.period, today
            if last == state:
                return
            last = state
            start = {"week": today - timedelta(days=6), "month": today.replace(day=1)}.get(self.period)
            visible = [iid for iid, day, suffix, label in index
                       if (start is None or start <= day <= today)
                       and (kind == FORMATS[0] or kind == suffix)
                       and all(term in label for term in terms)]
            table.selection_set([])
            table.focus("")
            table.set_children("", *visible)
            table.yview_moveto(0)
            count.configure(text=f"{len(visible)} of {len(index)} reports")
            self.remove_all.configure(state="normal" if self.unfiltered() and index else "disabled")
            self.update_actions()

        self.refresh = refresh
        trace = query.trace_add("write", refresh)
        table.bind("<Destroy>", lambda event: query.trace_remove("write", trace))
        table.bind("<<TreeviewSelect>>", self.update_actions)
        table.bind("<Double-1>", self.double_click)
        table.bind("<Return>", self.open_report)
        self.search.bind("<Down>", self.focus_rows)
        self.search.bind("<Return>", self.open_unique)
        for widget in (self.search, table):
            widget.bind("<Alt-Left>", lambda event: self.cycle(self.dates, -1))
            widget.bind("<Alt-Right>", lambda event: self.cycle(self.dates, 1))
            widget.bind("<Alt-Down>", lambda event: self.cycle(self.formats, 1))
            widget.bind("<Alt-Up>", lambda event: self.cycle(self.formats, -1))
        refresh()

    def change_range(self, value):
        self.period = RANGES[value]
        self.refresh()

    def cycle(self, control, step):
        values = control.cget("values")
        control.set(values[(values.index(control.get()) + step) % len(values)])
        self.change_range(self.dates.get())
        self.search.focus_set()
        return "break"

    def clear(self):
        self.dates.set("All dates")
        self.period = "all"
        self.formats.set(FORMATS[0])
        self.search.delete(0, "end")
        self.refresh()
        self.search.focus_set()

    def unfiltered(self):
        return self.period == "all" and self.formats.get() == FORMATS[0] and not self.search.get().strip()

    def focus_rows(self, event=None):
        rows = self.table.get_children()
        if rows:
            iid = (self.table.selection() or rows)[0]
            self.table.focus(iid)
            self.table.selection_set(iid)
            self.table.see(iid)
            self.table.focus_set()
        return "break"

    def open_unique(self, event):
        if len(self.table.get_children()) == 1:
            self.focus_rows()
            self.open_report()
        return "break"

    def double_click(self, event):
        iid = self.table.identify_row(event.y)
        if iid and self.table.identify_region(event.x, event.y) == "cell":
            self.table.selection_set(iid)
            self.open_report()

    def selected(self):
        selection = self.table.selection()
        return self.files[int(selection[0])] if selection else None

    def update_actions(self, event=None):
        item = self.selected()
        self.open_button.configure(state="normal" if item else "disabled", fg_color=ACCENT if item else "#E4E9DF")
        self.remove.configure(state="normal" if item else "disabled")
        if item:
            text = item.path.name
        elif not self.files:
            text = "Your first report will appear here after a lecture."
        elif not self.table.get_children():
            text = "No matches. Try another date or file type."
        else:
            text = "Select a report to see its full filename."
        self.detail.configure(text=text)

    def changed(self):
        messagebox.showwarning("Reports changed", "The file list changed. Check the refreshed list and try again.",
                               parent=self.app)
        self.reload()

    def open_report(self, event=None):
        item = self.selected()
        if not item:
            return
        if not item.unchanged():
            return self.changed()
        try:
            os.startfile(item.path)
        except OSError as exc:
            messagebox.showerror("Open report", str(exc), parent=self.app)

    def delete_all_reports(self):
        if not self.files or not self.unfiltered():
            return
        if not messagebox.askyesno("Delete all listed",
                f"Delete all {len(self.files)} listed exports across all dates?\n\n"
                "Lecture history remains. This cannot be undone.", parent=self.app, default="no", icon="warning"):
            return
        try:
            current = exports(REPORTS_DIR)
        except OSError as exc:
            messagebox.showerror("Cannot check reports", str(exc), parent=self.app)
            return
        if current != self.files:
            return self.changed()
        self.delete_files(self.files)

    def delete_report(self):
        item = self.selected()
        if item and messagebox.askyesno("Delete selected", f"Delete this report?\n\n{item.path.name}\n\n"
                                        "This cannot be undone.", default="no", parent=self.app):
            self.delete_files([item])

    def delete_files(self, items):
        removed = 0
        for item in items:
            try:
                if item.unchanged():
                    item.path.unlink()
                    removed += 1
            except OSError as exc:
                logger.warning("Cannot delete export %s: %s", item.path.name, exc)
        skipped = len(items) - removed
        msg = f"Deleted {removed} of {len(items)} exports."
        if skipped:
            msg += f"\nSkipped {skipped} changed, missing or locked files."
        messagebox.showinfo("Reports", msg, parent=self.app)
        self.reload()

    def filter_period(self, period):
        self.period = period
        self.app.show_reports()

    def generate_monthly_summary(self):
        from docx import Document
        from tkinter.simpledialog import askstring
        month = askstring("Monthly summary", "Month (YYYY-MM)", initialvalue=datetime.now().strftime("%Y-%m"))
        if not month:
            return
        try:
            month = datetime.strptime(month, "%Y-%m").strftime("%Y-%m")
        except ValueError:
            messagebox.showerror("Monthly summary", "Enter a month as YYYY-MM.")
            return
        from ui import maintenance_job
        button = self.summary
        button.configure(state="disabled", text="Preparing…")

        def build():
            rows = self.app.history.month(month)
            if not rows:
                return None
            doc = Document()
            doc.add_heading("Classroom observations | " + month, 0)
            doc.add_paragraph("Proposed results before faculty review in the ERP.")
            headers = ("Subject", "Student", "Sessions", "Present", "Review", "Not detected")
            table = doc.add_table(rows=1, cols=len(headers))
            table.style = "Light Grid Accent 6"
            for cell, label in zip(table.rows[0].cells, headers):
                cell.text = label
            for subject, student_id, label, total, present, review, unseen in rows:
                for cell, value in zip(table.add_row().cells, (subject, label, total, present, review, unseen)):
                    cell.text = str(value)
            path = REPORTS_DIR / f"Monthly_{month}_{datetime.now():%Y%m%d_%H%M%S_%f}.docx"
            doc.save(path)
            return path

        def finish(path=None, error=None):
            if button.winfo_exists():
                button.configure(state="normal", text="Monthly summary")
                if path:
                    self.filter_period("all")
            if error:
                messagebox.showerror("Monthly summary", str(error), parent=self.app)
            else:
                messagebox.showinfo("Monthly summary", path.name if path else
                                    "No recorded lectures in that month.", parent=self.app)

        maintenance_job(self.app, build, finish, lambda error: finish(error=error))
