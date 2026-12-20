import os
import logging
from ui import font, heading, quiet, ACCENT, MUTED
from datetime import datetime, timedelta
from tkinter import messagebox, ttk
import customtkinter as ctk

from config import (
    THEME_COLORS, FONT_FAMILY, REPORTS_DIR, REPORT_TIMESTAMP_FORMAT
)

logger = logging.getLogger(__name__)


class ReportsTab:
    def __init__(self, app):
        self.app = app
        self.period = "all"

    def render(self, container):
        container.columnconfigure(0, weight=1)
        container.columnconfigure(1, weight=0)
        container.columnconfigure(2, weight=0)
        container.rowconfigure(0, weight=1)

        layout = ctk.CTkFrame(container, fg_color="transparent")
        layout.pack(fill="both", expand=True, padx=30, pady=30)
        
        header = ctk.CTkFrame(layout, fg_color="transparent")
        header.pack(fill="x", pady=(0, 20))
        heading(header,"Reports").pack(side="left")
        quiet(header,"Monthly summary",self.generate_monthly_summary,height=42,width=165).pack(side="right")
        ranges = {"All dates":"all", "Last 7 days":"week", "This month":"month"}
        chooser = ctk.CTkSegmentedButton(layout,values=list(ranges),height=38,
                                         command=lambda value:self.filter_period(ranges[value]))
        chooser.set(next(name for name,key in ranges.items() if key==self.period))
        chooser.pack(anchor="w",pady=(0,14))
        filters = ctk.CTkFrame(layout, fg_color="transparent")
        filters.pack(fill="x", pady=(0, 10))
        search = ctk.CTkEntry(filters, placeholder_text="Search subject, date or file name", height=36)
        search.pack(side="left", fill="x", expand=True)
        count = ctk.CTkLabel(filters, text="")
        count.pack(side="right", padx=12)
        actions = ctk.CTkFrame(layout, fg_color="transparent")
        actions.pack(side="bottom", fill="x", pady=(12, 0))
        body = ctk.CTkFrame(layout, fg_color="#F1F3EB", corner_radius=15)
        body.pack(fill="both", expand=True)
        table = ttk.Treeview(body, columns=("Report", "Type", "Generated"), show="headings",
                             selectmode="browse", height=3)
        for label, width in (("Report", 380), ("Type", 70), ("Generated", 175)):
            table.heading(label, text=label, anchor="w")
            table.column(label, width=width, stretch=label=="Report")
        scroll = ctk.CTkScrollbar(body, width=13, command=table.yview)
        table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y", pady=9)
        table.pack(fill="both", expand=True, padx=(10,0), pady=9)
        today = datetime.now().date()
        start = {"week": today - timedelta(days=6), "month": today.replace(day=1)}.get(self.period)
        REPORTS_DIR.mkdir(exist_ok=True, parents=True)
        rows = []
        with os.scandir(REPORTS_DIR) as entries:
            for entry in entries:
                if not entry.name.endswith((".txt", ".docx", ".csv")) or entry.name.startswith("~$"):
                    continue
                try:
                    if not entry.is_file(follow_symlinks=False):
                        continue
                    stamp = datetime.fromtimestamp(entry.stat().st_mtime)
                except OSError:
                    continue
                if start is None or stamp.date() >= start:
                    rows.append((stamp, entry.name))
        rows.sort(reverse=True)

        empty = ctk.CTkLabel(body,text="",text_color=MUTED,fg_color="#FFFEF9",font=font(15))
        def refresh(event=None):
            table.delete(*table.get_children())
            query = search.get().strip().casefold()
            for i, (stamp, name) in enumerate(rows):
                date = stamp.strftime("%d %b %Y %H:%M")
                if query in (name + " " + date).casefold():
                    stem, suffix = name.rsplit(".", 1)
                    table.insert("", "end", iid=str(i), values=(stem, suffix.upper(), date))
            total = len(table.get_children())
            count.configure(text=f"{total} of {len(rows)} reports")
            update_actions()
            empty.place_forget()
            if not total:
                empty.configure(text="No results. Try another date or subject." if rows or self.period!="all"
                                else "Your first report will appear here after a lecture.")
                empty.place(relx=.5,rely=.55,anchor="center")

        def selected(event=None, delete=False):
            if not table.selection():
                messagebox.showinfo("Reports", "Select a report first.")
                return
            name = rows[int(table.selection()[0])][1]
            if delete:
                self.delete_report(name)
                return
            try:
                os.startfile(REPORTS_DIR / name)
            except OSError as exc:
                messagebox.showerror("Open report", str(exc))

        open_button = ctk.CTkButton(actions, text="Open report", height=42, font=font(14,True),
                                   text_color_disabled=MUTED, command=selected)
        open_button.pack(side="right")
        if rows:
            ctk.CTkButton(actions, text="Delete all exports", fg_color="transparent", hover_color="#FCE6DF",
                          text_color=THEME_COLORS["danger"], height=40,command=self.delete_all_reports).pack(side="left")
        remove_button = ctk.CTkButton(actions, text="Delete selected", fg_color="transparent", hover_color="#FCE6DF",
                      text_color=THEME_COLORS["danger"],height=40,
                      command=lambda: selected(delete=True))
        remove_button.pack(side="left")

        def update_actions(event=None):
            active = bool(table.selection())
            open_button.configure(state="normal" if active else "disabled",
                                  fg_color=ACCENT if active else "#E4E9DF")
            remove_button.configure(state="normal" if active else "disabled")

        table.bind("<<TreeviewSelect>>", update_actions)
        table.bind("<Double-1>", lambda event: selected() if table.identify_row(event.y) else None)
        table.bind("<Return>", selected)
        search.bind("<KeyRelease>", refresh)
        refresh()

    def delete_all_reports(self):
        if not os.path.exists(REPORTS_DIR):
            messagebox.showinfo("Empty", "No reports to delete.")
            return

        files = [f for f in os.listdir(REPORTS_DIR) if f.endswith(('.txt', '.docx', '.csv'))]
        if not files:
            messagebox.showinfo("Empty", "No reports to delete.")
            return

        confirm = messagebox.askyesno(
            "Confirm Delete All", 
            f"Are you sure you want to delete all {len(files)} exported reports across all dates?\n\nLecture history and separate score files remain. This action cannot be undone!",
            icon='warning'
        )
        if not confirm: return

        count = 0
        errors = 0
        for f in files:
            try:
                os.remove(os.path.join(REPORTS_DIR, f))
                count += 1
            except Exception as e:
                errors += 1
                logger.error(f"Failed to delete {f}: {e}")
        
        msg = f"Deleted {count} reports successfully."
        if errors > 0:
            msg += f"\n\n⚠️ Failed to delete {errors} files (Check if they are open)."
        
        messagebox.showinfo("Result", msg)
        self.app.show_reports()

    def delete_report(self, filename):
        confirm = messagebox.askyesno(
            "Confirm Delete", 
            f"Are you sure you want to delete this report?\n\n{filename}\n\nThis action cannot be undone."
        )
        
        if not confirm:
            return
        
        try:
            filepath = os.path.join(REPORTS_DIR, filename)
            if os.path.exists(filepath):
                os.remove(filepath)
                logger.info(f"Deleted report: {filename}")
                messagebox.showinfo("Success", f"Report deleted successfully!\n\n{filename}")
                self.app.show_reports()
            else:
                messagebox.showerror("Error", "Report file not found!")
                self.app.show_reports()
                
        except PermissionError:
            messagebox.showerror("Permission Denied", f"Cannot delete '{filename}'.\n\nThe file is likely OPEN in another program.\nClose it and try again.")
        except Exception as e:
            logger.error(f"Error deleting report: {e}")
            messagebox.showerror("Error", f"Failed to delete report:\n{str(e)}")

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
            rows = self.app.history.month(month)
            if not rows:
                messagebox.showinfo("Summary", "No recorded lectures in that month.")
                return
            doc = Document()
            doc.add_heading("Classroom observations | " + month, 0)
            doc.add_paragraph("Proposed results before faculty review in the ERP.")
            headers = ("Subject", "Student", "Sessions", "Present", "Review", "Not detected")
            table = doc.add_table(rows=1, cols=len(headers))
            table.style = "Light Grid Accent 1"
            for cell, label in zip(table.rows[0].cells, headers):
                cell.text = label
            for subject, student_id, label, total, present, review, unseen in rows:
                for cell, value in zip(table.add_row().cells, (subject, label, total, present, review, unseen)):
                    cell.text = str(value)
            path = REPORTS_DIR / f"Monthly_{month}_{datetime.now():%Y%m%d_%H%M%S}.docx"
            doc.save(path)
            self.filter_period("all")
            messagebox.showinfo("Monthly summary", path.name)
        except Exception as exc:
            messagebox.showerror("Monthly summary", str(exc))
