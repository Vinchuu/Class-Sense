"""Review draft metadata without showing student names or photographs."""
from tkinter import ttk
import customtkinter as ctk
from ui import font, quiet, ACCENT, MUTED, RUST, SURFACE


class DraftReview(ctk.CTkToplevel):
    def __init__(self, dashboard):
        super().__init__(dashboard.app)
        self.dashboard = dashboard
        self.locked = False
        self.title("ClassSense · Interrupted lectures")
        self.geometry("810x530")
        self.minsize(700, 460)
        self.transient(dashboard.app)
        self.protocol("WM_DELETE_WINDOW", self.cancel)
        self.bind("<Escape>", lambda event: self.cancel())
        self.records = dashboard.app.history.draft_summaries()
        ctk.CTkLabel(self, text="Interrupted lectures", font=font(22, True)).pack(
            anchor="w", padx=22, pady=(16, 0))
        ctk.CTkLabel(self, text="Save a local report using the available checkpoints. No email will be sent.",
                     text_color=MUTED).pack(anchor="w", padx=22, pady=(0, 8))
        self.search = ctk.CTkEntry(self, height=38, placeholder_text="Search subject, term, date or start time")
        self.search.pack(fill="x", padx=20, pady=(0, 10))
        self.search.bind("<KeyRelease>", self.filter)
        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.pack(side="bottom", fill="x", padx=20, pady=16)
        self.save = ctk.CTkButton(footer, text="Save report", height=42, command=self.submit)
        self.save.pack(side="right")
        self.back = quiet(footer, "Cancel", self.cancel, height=42, width=100)
        self.back.pack(side="right", padx=10)
        self.count = ctk.CTkLabel(footer, text="", text_color=MUTED)
        self.count.pack(side="left")
        self.detail = ctk.CTkLabel(self, text="", anchor="w", justify="left", wraplength=600,
                                   height=62, corner_radius=12, fg_color=SURFACE, padx=14,
                                   font=font(14, True))
        self.detail.pack(side="bottom", fill="x", padx=20, pady=(10, 0))
        body = ctk.CTkFrame(self, fg_color=SURFACE)
        body.pack(fill="both", expand=True, padx=20)
        widths = {"Subject / term": 210, "Date": 104, "Start": 86, "Last saved": 100, "Checks": 72, "Views": 64}
        self.table = ttk.Treeview(body, columns=list(widths), show="headings", selectmode="browse")
        scale = body._get_widget_scaling()
        for name, width in widths.items():
            self.table.heading(name, text=name, anchor="w")
            self.table.column(name, width=round(width*scale), stretch=name=="Subject / term")
        scroll = ttk.Scrollbar(body, command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.table.pack(fill="both", expand=True)
        self.table.tag_configure("unavailable", foreground=RUST)
        self.table.bind("<<TreeviewSelect>>", self.choose)
        self.filter()
        self.grab_set()
        self.search.focus_set()

    def filter(self, event=None):
        if self.locked:
            return
        words = self.search.get().casefold().split()
        self.table.delete(*self.table.get_children())
        for i, row in enumerate(self.records):
            title = " · ".join(filter(None, (row["subject"], row["term"])))
            fields = (title, row["day"], row["start"], row["last"])
            text = " ".join(fields).casefold()
            if all(word in text for word in words):
                self.table.insert("", "end", iid=str(i), values=(*fields, row["points"], row["views"]),
                                  tags=() if row["readable"] else ("unavailable",))
        self.count.configure(text=f"{len(self.table.get_children())} of {len(self.records)} drafts")
        self.choose()

    def choose(self, event=None):
        if self.locked:
            return
        selected = self.table.selection()
        row = self.records[int(selected[0])] if selected else None
        enabled = bool(row and row["readable"])
        if not row:
            text = "Select a draft to check its roster size and times." if self.table.get_children() else "No matching drafts."
        elif not enabled:
            text = "This draft cannot be read. Check the original Windows account or restore a backup."
        else:
            title = " · ".join(filter(None, (row["subject"], row["term"])))
            counts = "   ·   ".join(f"{n} {label}" + ("" if n == 1 else "s")
                                    for n, label in ((row["size"], "student"), (row["points"], "checkpoint"),
                                                     (row["views"], "camera view")))
            text = (f"{title}   /   {row['day']}   /   {row['start']} – {row['last']}\n"
                    f"{counts}   ·   Draft {row['key'][:8]}")
        self.detail.configure(text=text, text_color=ACCENT if enabled else MUTED)
        self.save.configure(state="normal" if enabled else "disabled")
        return row if enabled else None

    def submit(self):
        tab = self.dashboard.app.live_capture_tab
        row = self.choose()
        if not row or tab.busy or tab.lecture:
            return
        self.locked = True
        self.back.configure(state="disabled")
        self.search.configure(state="disabled")
        self.table.state(["disabled"])
        self.dashboard.recover(row["key"], self.save, self)

    def unlock(self):
        self.locked = False
        self.search.configure(state="normal")
        self.back.configure(state="normal")
        self.table.state(["!disabled"])
        self.choose()

    def cancel(self):
        if not self.locked:
            self.destroy()
