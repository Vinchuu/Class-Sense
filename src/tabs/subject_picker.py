"""Search the configured lecture subjects without changing the selection on cancel."""
import re
from tkinter import Misc, ttk
import customtkinter as ctk
from ui import font, heading, keyboard_target, quiet, MUTED, SURFACE


def subject_matches(name, words):
    # Match single-letter division codes as labels, not letters inside other words.
    name = name.casefold()
    if "division" in words:
        for code in words:
            if len(code) == 1 and not re.search(r"\bdivision[\s-]+" + re.escape(code) + r"\b", name):
                return False
    return all(word in name for word in words)


def short_subject(title, measure, limit=205):
    """Keep the distinguishing suffix visible on a compact button."""
    if measure(title) <= limit:
        return title
    count = min(len(title)-1, 70)
    while count > 1:
        tail = max(1, count//3)
        text = title[:count-tail].rstrip() + "…" + title[-tail:].lstrip()
        if measure(text) <= limit:
            return text
        count -= 1
    return "…"


class SubjectPicker(ctk.CTkToplevel):
    def __init__(self, parent, button, subjects, current, choose):
        super().__init__(parent)
        self.button = button
        self.choose = choose
        self.subjects = tuple(subjects)
        self.title("ClassSense · Choose a subject")
        self.geometry("640x455")
        self.minsize(520,400)
        self.transient(parent)
        self.protocol("WM_DELETE_WINDOW", self.cancel)
        self.bind("<Escape>", self.cancel)
        panel = ctk.CTkFrame(self, corner_radius=18, fg_color=SURFACE)
        panel.pack(fill="both", expand=True, padx=16, pady=16)
        heading(panel, "Choose a subject").pack(anchor="w", padx=18, pady=(14,8))
        self.query = ctk.StringVar(master=self)
        self.search = ctk.CTkEntry(panel, textvariable=self.query, height=44)
        self.search.pack(fill="x", padx=18)
        actions = ctk.CTkFrame(panel, fg_color="transparent")
        actions.pack(side="bottom", fill="x", padx=18, pady=(6,14))
        self.count = ctk.CTkLabel(actions, text="", text_color=MUTED)
        self.count.pack(side="left")
        self.confirm = keyboard_target(ctk.CTkButton(actions, text="Use subject", height=44, command=self.accept))
        self.confirm.pack(side="right")
        keyboard_target(quiet(actions, "Cancel", self.cancel, width=90, height=44)).pack(side="right", padx=10)
        self.detail = ctk.CTkLabel(panel, text="", anchor="w", justify="left",
                                   font=font(14, True), wraplength=430)
        self.detail.pack(side="bottom", fill="x", padx=18)
        body = ctk.CTkFrame(panel, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=18, pady=10)
        ttk.Style(self).configure("Subject.Treeview", rowheight=round(44*body._get_widget_scaling()))
        self.table = ttk.Treeview(body, columns=("subject",), show="headings", selectmode="browse",
                                  style="Subject.Treeview", height=3)
        self.table.heading("subject", text="Search by any part of the subject name", anchor="w")
        bar = ttk.Scrollbar(body, command=self.table.yview)
        bar.pack(side="right", fill="y")
        self.table.configure(yscrollcommand=bar.set)
        self.table.pack(fill="both", expand=True)
        for i, name in enumerate(self.subjects):
            self.table.insert("", "end", iid=str(i), values=(name,))
        self.table.bind("<<TreeviewSelect>>", self.selected)
        self.table.bind("<Return>", self.accept)
        self.table.bind("<Double-1>", self.accept)
        self.search.bind("<Return>", self.accept)
        self.search.bind("<Down>", lambda e: self.move(1))
        self.search.bind("<Up>", lambda e: self.move(-1))
        self.query.trace_add("write", self.refresh)
        self.refresh()
        if current in self.subjects:
            self.select(str(self.subjects.index(current)))
        self.grab_set()
        self.bind("<Map>", self.focus_search, add="+")

    def focus_search(self, event):
        if event.widget is self:
            self.after_idle(self.search.focus_set)

    def refresh(self, *_):
        words = self.query.get().casefold().split()
        self.visible = [str(i) for i,name in enumerate(self.subjects)
                        if subject_matches(name, words)]
        self.table.selection_set([])
        self.table.focus("")
        self.table.set_children("", *self.visible)
        self.table.yview_moveto(0)
        self.count.configure(text=f"{len(self.visible)} of {len(self.subjects)}")
        if len(self.visible) == 1:
            self.select(self.visible[0])
        self.selected()

    def select(self, iid):
        self.table.selection_set(iid)
        self.table.focus(iid)
        self.table.see(iid)

    def move(self, delta):
        if self.visible:
            focus = self.table.focus()
            i = self.visible.index(focus) + delta if focus in self.visible else (0 if delta > 0 else -1)
            self.select(self.visible[i % len(self.visible)])
        return "break"

    def selected(self, event=None):
        choice = self.table.selection()
        hint = "Use ↑ or ↓ to select a subject." if self.visible else "No matching subject."
        if not self.subjects:
            hint = "Add a subject in Settings first."
        self.detail.configure(text=self.subjects[int(choice[0])] if choice else hint)
        self.confirm.configure(state="normal" if choice else "disabled")

    def accept(self, event=None):
        choice = self.table.selection()
        if choice and choice[0] in self.visible:
            name = self.subjects[int(choice[0])]
            self.cancel()
            self.choose(name)
        return "break"

    def cancel(self, event=None):
        self.destroy()
        Misc.focus_set(self.button)
        return "break"
