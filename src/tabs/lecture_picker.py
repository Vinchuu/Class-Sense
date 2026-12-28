"""A paged lecture selector. Only the chosen session opens student records."""
from tkinter import ttk
import customtkinter as ctk
from ui import OptionMenu
from ui import keyboard_target, font, quiet, MUTED, SURFACE


class LecturePicker(ctk.CTkToplevel):
    def __init__(self, parent):
        super().__init__(parent)
        self.owner = parent
        self.title("ClassSense · Switch lecture")
        self.geometry("800x520")
        self.minsize(680, 425)
        self.transient(parent)
        self.pending = None
        self.offset = 0
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda event: self.close())
        ctk.CTkLabel(self, text="Switch lecture", font=font(22, True)).pack(
            anchor="w", padx=20, pady=(16, 10))
        ctk.CTkLabel(self, text="Search by subject, term, date, time or #reference", text_color=MUTED).pack(
            anchor="w", padx=20)
        tools = ctk.CTkFrame(self, fg_color="transparent")
        tools.pack(fill="x", padx=20, pady=(0, 12))
        self.status = OptionMenu(tools, values=["All lectures", "Needs review", "Review",
                                                     "Not detected", "All present", "Saved place"],
                                        height=44, width=155, command=lambda value: self.refresh())
        self.status.pack(side="right", padx=(10, 0))
        self.query = ctk.StringVar(master=self)
        self.search = ctk.CTkEntry(tools, height=44, textvariable=self.query)
        self.search.pack(fill="x", expand=True)
        self.trace = self.query.trace_add("write", self.changed)
        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.pack(side="bottom", fill="x", padx=20, pady=14)
        self.newer = quiet(footer, "Newer", lambda: self.refresh(self.offset-12), width=78, height=44)
        self.newer.pack(side="left")
        self.page = ctk.CTkLabel(footer, text="", text_color=MUTED)
        self.page.pack(side="left", padx=10)
        self.older = quiet(footer, "Older", lambda: self.refresh(self.offset+12), width=78, height=44)
        self.older.pack(side="left")
        self.confirm = ctk.CTkButton(footer, text="Open lecture", command=self.open_selected, height=44)
        self.confirm.pack(side="right")
        cancel = quiet(footer, "Cancel", self.close, width=84, height=44)
        cancel.pack(side="right", padx=8)
        for button in (self.newer, self.older, self.confirm, cancel):
            keyboard_target(button)
        self.title_detail = ctk.CTkLabel(self, text="", anchor="w", wraplength=590, justify="left")
        self.title_detail.pack(side="bottom", fill="x", padx=20)
        body = ctk.CTkFrame(self, fg_color=SURFACE)
        body.pack(fill="both", expand=True, padx=20)
        widths = {"Subject / term": 220, "Date": 106, "Start": 85, "End": 85, "To check": 82, "Reference": 95}
        ttk.Style(self).configure("Lecture.Treeview", rowheight=round(44*body._get_widget_scaling()))
        self.table = ttk.Treeview(body, style="Lecture.Treeview", columns=list(widths), show="headings", selectmode="browse")
        for name, width in widths.items():
            self.table.heading(name, text=name, anchor="w")
            self.table.column(name, width=round(width*body._get_widget_scaling()), stretch=name=="Subject / term")
        scroll = ttk.Scrollbar(body, command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.table.pack(fill="both", expand=True)
        self.table.bind("<<TreeviewSelect>>", self.selected)
        self.table.bind("<Return>", self.open_selected)
        self.table.bind("<Double-1>", self.open_selected)
        self.search.bind("<Return>", self.open_selected)
        self.search.bind("<Down>", self.focus_rows)
        self.refresh()
        self.grab_set()
        self.bind("<Map>", self.focus_search, add="+")

    def focus_search(self, event):
        if event.widget is self:
            self.after_idle(self.search.focus_set)

    def changed(self, *args):
        if self.pending:
            self.after_cancel(self.pending)
        self.pending = self.after(140, self.refresh)
        self.confirm.configure(state="disabled")
        self.newer.configure(state="disabled")
        self.older.configure(state="disabled")

    def refresh(self, offset=0):
        if self.pending:
            self.after_cancel(self.pending)
            self.pending = None
        self.offset = max(0, offset)
        records = self.owner.app.history.find_lectures(self.query.get(), status=self.status.get(),
                                                       offset=self.offset, show_finish=True)
        self.table.delete(*self.table.get_children())
        self.keys = []
        for day, start, end, title, _, _, review, unseen, key in records[:12]:
            self.table.insert("", "end", iid=str(len(self.keys)),
                              values=(title, day, start, end, review+unseen, "#"+key[-6:]))
            self.keys.append(key)
        self.table.yview_moveto(0)
        self.page.configure(text=f"Page {self.offset//12+1}" if records else "No matches")
        self.newer.configure(state="normal" if self.offset else "disabled")
        self.older.configure(state="normal" if len(records)>12 else "disabled")
        if len(self.keys) == 1:
            self.table.selection_set("0")
        self.selected()

    def focus_rows(self, event=None):
        if self.pending:
            self.refresh()
        if self.keys:
            row = self.table.selection() or ("0",)
            self.table.focus(row[0])
            self.table.selection_set(row[0])
            self.table.see(row[0])
            self.table.focus_set()
        return "break"

    def selected(self, event=None):
        enabled = self.table.selection() and not self.pending
        self.title_detail.configure(text=self.table.item(self.table.selection()[0], "values")[0]
                                    if enabled else "Select a lecture to see its full subject.")
        self.confirm.configure(state="normal" if enabled else "disabled")

    def open_selected(self, event=None):
        if self.pending:
            self.refresh()
        rows = self.table.selection()
        if not rows:
            return
        key = self.keys[int(rows[0])]
        status = self.status.get()
        self.close()
        self.owner.load(key, status if status in ("Needs review", "Review", "Not detected") else "All")

    def close(self):
        if self.pending:
            self.after_cancel(self.pending)
        self.query.trace_remove("write", self.trace)
        self.destroy()
        self.owner.grab_set()
        self.owner.focus_set()
