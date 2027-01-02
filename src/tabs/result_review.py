"""Read-only faculty review of the current lecture, using existing report photos."""
from io import BytesIO
from tkinter import Misc, ttk

import customtkinter as ctk
from ui import OptionMenu
from PIL import Image, ImageStat

from core.attendance import explain_decision, explain_attendance
from core.roster import review_match, review_query
from core.capture_schedule import lecture_coverage, timing_warning
from tabs.evidence_image import EvidenceImage
from ui import ACCENT, INK, MUTED, RUST, SURFACE, WASH, font, keyboard_target, quiet


def photo_index(lecture, positions=None):
    """Match the checkpoint, camera and face numbering in the DOCX."""
    photos, by_student = [], {}
    for i in (range(1, len(lecture.captures)+1) if positions is None else positions):
        view = lecture.captures[i-1]
        point = view.checkpoint or i
        photos.append((point, view, None))
        for number, face in enumerate(view.detections, 1):
            if face.student:
                by_student.setdefault(face.student, []).append((point, view, number))
    return photos, by_student


def preview_image(view, number):
    with Image.open(BytesIO(view.image_bytes())) as original:
        if number is None:
            return original.convert("RGB")
        x, y, right, bottom = view.detections[number-1].box
        pad = max(12, (right-x)//3)
        area = (max(0, x-pad), max(0, y-pad), min(original.width, right+pad),
                min(original.height, bottom+pad))
        patch = original.crop(area)
        if min(patch.size) < 1:
            raise ValueError("Invalid face bounds")
        return patch.convert("RGB")


def dark_crop(photo):
    # Sample the center so the padding around the face has less influence.
    w, h = photo.size
    center = photo.crop((w//4, h//4, w-w//4, h-h//4))
    return ImageStat.Stat(center.convert("L")).mean[0] < 50


class ResultReview(ctk.CTkToplevel):
    def __init__(self, parent, lecture, results, status, review_updates, *, positions=None):
        super().__init__(parent)
        heading = "Report preview" if positions is not None else "Faculty review"
        self.title("ClassSense · " + heading)
        self.transient(parent)
        self.geometry("760x560")
        self.minsize(650, 500)
        self.lecture = lecture
        self.results = results
        self.photos, self.by_student = photo_index(lecture, positions)
        self.conflicts = {d.student for view in lecture.captures for d in view.detections
                          if d.decision in ("roster conflict", "camera conflict")}
        self.weak = {d.student for view in lecture.captures for d in view.detections
                     if d.decision == "weak support"}
        from core.continuity import transitions, region_changes
        self.transitions = region_changes(lecture)
        self.transitions.update(transitions(lecture))
        from core.presentation import repeated_warnings
        self.repeated = repeated_warnings(lecture.captures)
        self.pairs = lecture.repeated_pairs()
        self.counts = lecture.counts()
        from core.continuity import review_priorities
        self.priorities = review_priorities(lecture, results, self.counts)
        self.total = len(lecture.checkpoints())
        self.review_updates = review_updates
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=20, pady=(14, 10))
        ctk.CTkLabel(top, text=heading, font=font(21, True)).pack(side="left")
        done = ctk.CTkButton(top, text="Done", width=86, height=44, command=self.destroy)
        keyboard_target(done).pack(side="right")
        self.conceal = quiet(top, "Hide", self.hide, width=86, height=44)
        keyboard_target(self.conceal)
        self.hint = ctk.CTkLabel(top, text="", font=font(12), text_color=MUTED)
        self.hint.pack(side="right", padx=6)
        self.cover = ctk.CTkFrame(self, fg_color=SURFACE)
        self.roster = ctk.CTkFrame(self, fg_color=SURFACE)
        self.viewer = ctk.CTkFrame(self, fg_color=SURFACE)
        self.build_cover(status)
        self.build_roster()
        self.build_viewer()
        self.bind("<Escape>", lambda e: self.destroy() if self.cover.winfo_ismapped() else self.hide())
        self.bind("<Left>", lambda e: self.navigate(-1))
        self.bind("<Right>", lambda e: self.navigate(1))
        self.bind("<Control-f>", self.find_student)
        self.bind("<Alt-Down>", lambda event: self.cycle_filter(1))
        self.bind("<Alt-Up>", lambda event: self.cycle_filter(-1))
        self.bind("<BackSpace>", self.viewer_action(self.return_to_row))
        self.bind("<Key-n>", self.viewer_action(self.next_pending))
        self.bind("<Key-a>", self.viewer_action(self.toggle_scope))
        self.hide()
        self.grab_set()
        self.focus_set()

    def build_cover(self, status):
        ctk.CTkLabel(self.cover, text=status, wraplength=540, text_color=MUTED,
                     font=font(15, True)).pack(pady=(20, 12))
        stats = ctk.CTkFrame(self.cover, fg_color="transparent")
        stats.pack(fill="x", padx=16)
        for i, label in enumerate(("Present", "Review", "Not detected")):
            stats.columnconfigure(i, weight=1, uniform="count")
            color = ACCENT if i == 0 else RUST if i == 1 else INK
            card = ctk.CTkFrame(stats, fg_color=WASH if i == 0 else "#F4F3EC")
            card.grid(row=0, column=i, sticky="ew", padx=4)
            count = list(self.results.values()).count(label)
            ctk.CTkLabel(card, text=str(count), font=font(30, True), text_color=color).pack(pady=(12, 0))
            ctk.CTkLabel(card, text=label, text_color=color).pack(pady=(0, 12))
        coverage = lecture_coverage(self.lecture)
        summary = f"{len(self.results)} students"
        if coverage:
            summary += "    /    " + coverage.summary()
        ctk.CTkLabel(self.cover, text=summary, text_color=RUST if coverage and coverage.missing else MUTED,
                     font=font(14, True)).pack(pady=(14, 0))
        if timing_warning(self.lecture, coverage):
            ctk.CTkLabel(self.cover, text="Check the report for missing or conflicting capture times.",
                         text_color=RUST).pack()
        elif coverage and coverage.missing:
            ctk.CTkLabel(self.cover, text="Check the report for gaps in camera evidence.",
                         text_color=RUST).pack()
        ctk.CTkLabel(self.cover, text="Student names and photos are hidden.", text_color=MUTED).pack(pady=(24, 4))
        actions = ctk.CTkFrame(self.cover, fg_color="transparent")
        actions.pack()
        show = ctk.CTkButton(actions, text="Show roster", height=44, command=self.full_roster)
        keyboard_target(show).pack(side="left", padx=5)
        pending = sum(status != "Present" for status in self.results.values())
        if pending:
            self.check_cases = quiet(actions, f"To check ({pending})", self.check_roster, height=44)
            keyboard_target(self.check_cases).pack(side="left", padx=5)
        ctk.CTkLabel(self.cover, text="Press Esc to hide the roster or photos.", text_color=MUTED).pack(pady=6)

    def full_roster(self):
        self.open_filter("All")

    def check_roster(self):
        self.open_filter("To check")

    def open_filter(self, mode):
        self.search.delete(0, "end")
        self.mode.set(mode)
        self.refresh()
        self.reveal()
        if mode == "To check":
            self.focus_row()

    def build_roster(self):
        tools = ctk.CTkFrame(self.roster, fg_color="transparent")
        tools.pack(fill="x", padx=16, pady=12)
        self.mode = OptionMenu(tools, values=["All", "To check", "Review", "Not detected", "Present", "Present (1–2 hits)", "Review (1 hit)"] + (["Roster conflict"] if self.conflicts else [])
                                       + (["Weak support"] if self.weak else [])
                                       + (["Repeated flags"] if self.repeated else [])
                                       + (["Check present"] if self.priorities else []),
                                       height=44, command=self.refresh)
        self.mode.pack(side="right", padx=(10, 0))
        self.search = ctk.CTkEntry(tools, placeholder_text="Name, =001 or @A", height=44)
        self.search.pack(side="left", fill="x", expand=True)
        self.search.bind("<KeyRelease>", self.refresh)
        self.search.bind("<Return>", self.open_unique)
        self.search.bind("<Down>", self.focus_row)
        # Resolve modified arrows before the entry's plain Down handler.
        self.search.bind("<Alt-Down>", lambda event: self.cycle_filter(1))
        self.search.bind("<Alt-Up>", lambda event: self.cycle_filter(-1))
        for action in ("<<Paste>>", "<<Cut>>"):
            self.search.bind(action, lambda event: self.after_idle(self.refresh))
        footer = ctk.CTkFrame(self.roster, fg_color="transparent")
        footer.pack(side="bottom", fill="x", padx=16, pady=12)
        self.counter = ctk.CTkLabel(footer, text="", text_color=MUTED)
        self.counter.pack(side="left")
        self.open_photo = ctk.CTkButton(footer, text="View evidence", height=44, command=self.open_evidence)
        keyboard_target(self.open_photo).pack(side="right")
        if self.review_updates:
            updates = quiet(footer, "Review appearance updates",
                            lambda: self.review_updates(self, self.lecture), height=44)
            keyboard_target(updates).pack(side="right", padx=10)
        body = ctk.CTkFrame(self.roster, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=16)
        ttk.Style(self).configure("Review.Treeview", rowheight=round(44*body._get_widget_scaling()))
        self.table = ttk.Treeview(body, style="Review.Treeview", columns=("Student", "Observations", "Status"),
                                  show="headings", selectmode="browse")
        for name, width in (("Student", 240), ("Observations", 138), ("Status", 130)):
            self.table.heading(name, text=name, anchor="w")
            self.table.column(name, width=round(width*self.roster._get_widget_scaling()), stretch=name=="Student")
        scroll = ttk.Scrollbar(body, command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.table.pack(fill="both", expand=True)
        self.empty = ctk.CTkLabel(body, text="No matching students. Clear search or change the filter.",
                                  text_color=MUTED, fg_color=SURFACE, corner_radius=10, height=44)
        self.table.tag_configure("pending", foreground=RUST)
        # The lecture snapshot is immutable. Keep each row linked to its original
        # student while filtering, even when several divisions reuse a roll.
        self.row_keys = {}
        self.entries = []
        for index, (key, result) in enumerate(self.results.items()):
            iid = str(index)
            label = self.lecture.label(key)
            self.row_keys[iid] = key
            self.entries.append((iid, key, result, label))
            self.table.insert("", "end", iid=iid,
                              values=(label, f"{self.counts[key]}/{self.total}", result),
                              tags=("pending",) if result != "Present" else ())
        self.table.bind("<<TreeviewSelect>>", self.selected)
        self.table.bind("<Return>", self.open_evidence)
        self.table.bind("<Double-1>", self.open_evidence)
        self.refresh()

    def cycle_filter(self, direction):
        if self.roster.winfo_ismapped():
            values = self.mode.cget("values")
            index = values.index(self.mode.get())
            self.mode.set(values[(index + direction) % len(values)])
            self.refresh()
            self.search.focus_set()
        return "break"

    def viewer_action(self, action):
        def run(event):
            if self.viewer.winfo_ismapped():
                action()
                return "break"
        return run

    def toggle_scope(self):
        self.change_scope("All photos" if self.scope.get() == "Related faces" else "Related faces")

    def find_student(self, event):
        if self.viewer.winfo_ismapped():
            self.reveal()
        if self.roster.winfo_manager():
            self.search.focus_set()
            self.search.select_range(0, "end")
        return "break"

    def return_to_row(self):
        self.reveal()
        self.focus_row()

    def focus_row(self, event=None):
        self.refresh()
        if self.visible:
            iid = (self.table.selection() or self.table.get_children())[0]
            self.table.selection_set(iid)
            self.table.focus(iid)
            self.table.see(iid)
            self.table.focus_set()
        return "break"

    def open_unique(self, event=None):
        self.refresh()
        if len(self.visible) == 1:
            self.table.selection_set(self.table.get_children()[0])
            self.open_evidence()
        return "break"

    def refresh(self, event=None):
        query, mode = review_query(self.search.get()), self.mode.get()
        if getattr(self, "last_filter", None) == (query, mode):
            return
        self.last_filter = (query, mode)
        self.table.selection_set([])
        self.table.focus("")
        shown = []
        self.visible = []
        for iid, key, result, label in self.entries:
            if mode == "To check" and result == "Present":
                continue
            if mode == "Check present":
                if key not in self.priorities:
                    continue
            elif mode == "Repeated flags":
                if key not in self.repeated:
                    continue
            elif mode == "Weak support":
                if key not in self.weak:
                    continue
            elif mode == "Roster conflict":
                if key not in self.conflicts:
                    continue
            elif mode == "Review (1 hit)":
                if result != "Review" or self.counts[key] != 1:
                    continue
            elif mode == "Present (1–2 hits)":
                if result != "Present" or not 1 <= self.counts[key] <= 2:
                    continue
            elif mode not in ("All", "To check") and result != mode:
                continue
            if review_match(label, query):
                shown.append(iid)
                self.visible.append(key)
        self.pending_rows = [iid for iid in shown if self.results[self.row_keys[iid]] != "Present"]
        self.table.set_children("", *shown)
        if shown:
            self.empty.place_forget()
        else:
            self.empty.place(relx=.5, rely=.55, anchor="center")
        self.table.yview_moveto(0)
        if len(self.visible) == 1 and self.search.get().strip():
            self.table.selection_set(self.table.get_children()[0])
        self.counter.configure(text=f"{len(self.visible)} of {len(self.results)} students")
        self.selected()

    def selected(self, event=None):
        self.open_photo.configure(state="normal" if self.table.selection() and self.photos else "disabled")

    def navigate(self, delta):
        if self.viewer.winfo_ismapped():
            self.step(delta)

    def show(self, panel):
        hint = {self.roster: "Ctrl+F  Search     Alt+↑ ↓  Filter",
                self.viewer: "N  Next to check     A  Switch photos"}
        self.hint.configure(text=hint.get(panel, ""))
        if panel is not self.viewer:
            self.original_crop = None
            self.image_area.load()
        for page in (self.cover, self.roster, self.viewer):
            page.pack_forget()
        panel.pack(fill="both", expand=True, padx=20, pady=(0, 18))

    def hide(self):
        self.show(self.cover)
        self.conceal.pack_forget()
        self.focus_set()

    def reveal(self):
        self.show(self.roster)
        self.conceal.pack(side="right", padx=8)
        self.search.focus_set()

    def build_viewer(self):
        toolbar = ctk.CTkFrame(self.viewer, fg_color="transparent")
        toolbar.pack(fill="x", padx=14, pady=10)
        self.back = quiet(toolbar, "Back to roster", self.return_to_row, height=44)
        keyboard_target(self.back).pack(side="left")
        self.advance = quiet(toolbar, "Next to check", self.next_pending, width=118, height=44)
        keyboard_target(self.advance).pack(side="left", padx=8)
        self.scope = ctk.CTkSegmentedButton(toolbar, values=["Related faces", "All photos"],
                                            command=self.change_scope, height=44)
        self.scope.pack(side="right")
        self.name = ctk.CTkLabel(self.viewer, text="", font=font(16, True), wraplength=570)
        self.name.pack()
        self.note = ctk.CTkLabel(self.viewer, text="", text_color=MUTED, wraplength=570)
        self.note.pack(pady=(0, 4))
        nav = ctk.CTkFrame(self.viewer, fg_color="transparent")
        nav.pack(side="bottom", fill="x", padx=16, pady=10)
        self.previous = quiet(nav, "Previous", lambda: self.step(-1), width=96, height=44)
        keyboard_target(self.previous).pack(side="left")
        self.next = quiet(nav, "Next", lambda: self.step(1), width=96, height=44)
        keyboard_target(self.next).pack(side="right")
        self.caption = ctk.CTkLabel(nav, text="", font=font(13, True), wraplength=340)
        self.caption.pack(side="left", padx=12)
        self.zoom_tools = ctk.CTkFrame(nav, fg_color="transparent")
        self.zoom_tools.pack(side="right", padx=12)
        for text, command in (("−", lambda: self.image_area.magnify(.5)),
                              ("Fit", lambda: self.image_area.fit()),
                              ("+", lambda: self.image_area.magnify(2))):
            button = quiet(self.zoom_tools, text, command, width=46, height=44)
            keyboard_target(button).pack(side="left", padx=2)
        self.original_crop = None
        self.light = quiet(nav, "Brighten", self.toggle_light, width=86, height=44)
        keyboard_target(self.light)
        self.image_area = EvidenceImage(self.viewer)
        self.image_area.pack(fill="both", expand=True, padx=16)

    def next_pending(self):
        """Stay within the current search and status filter, wrapping at the end."""
        if not self.next_row:
            return
        self.table.selection_set(self.next_row)
        self.table.focus(self.next_row)
        self.table.see(self.next_row)
        self.open_evidence()

    def open_evidence(self, event=None):
        selected = self.table.selection()
        if not selected or not self.photos:
            return
        if selected[0] not in self.table.get_children():
            return
        self.key = self.row_keys[selected[0]]
        others = [iid for iid in self.pending_rows if iid != selected[0]]
        self.next_row = next((iid for iid in others if int(iid) > int(selected[0])),
                             others[0] if others else None)
        self.advance.configure(state="normal" if self.next_row else "disabled")
        reason = explain_attendance(self.results[self.key], self.counts[self.key],
                                    strict=self.lecture.strict_timing, paired=self.lecture.paired_timing,
                                    guarded=self.lecture.guarded_timing, solo=self.lecture.solo_threshold)
        position = ""
        if selected[0] in self.pending_rows:
            position = f"   ·   Case {self.pending_rows.index(selected[0])+1} of {len(self.pending_rows)}"
        if self.mode.get() == "Check present":
            reason += "\n" + " · ".join(self.priorities.get(self.key, ()))
        self.name.configure(text=f"{self.lecture.label(self.key)}   ·   {self.results[self.key]}{position}\n{reason}")
        self.show(self.viewer)
        Misc.focus_set(self.back)
        self.change_scope("Related faces")

    def change_scope(self, value):
        self.scope.set(value)
        self.items = self.photos if value == "All photos" else self.by_student.get(self.key, [])
        self.index = 0
        self.step(0)

    def toggle_light(self):
        if self.original_crop is None:
            return
        brighten = self.image_area.photo is self.original_crop
        photo = self.original_crop
        if brighten:
            curve = [round(255 * (i / 255) ** .65) for i in range(256)]
            photo = photo.point(curve * 3)
        self.image_area.load(photo)
        self.light.configure(text="Original" if brighten else "Brighten")

    def step(self, delta):
        target = max(0, min(self.index+delta, len(self.items)-1))
        if delta and target == self.index:
            return
        self.original_crop = None
        self.light.pack_forget()
        self.index = target
        self.previous.configure(state="normal" if self.index else "disabled")
        self.next.configure(state="normal" if self.index+1 < len(self.items) else "disabled")
        self.image_area.load()
        for button in self.zoom_tools.winfo_children():
            button.configure(state="disabled")
        if not self.items:
            self.caption.configure(text="No related faces")
            self.note.configure(text="No candidate in these photos. This does not establish absence.")
            self.image_area.load(message="Choose All photos to inspect the lecture manually.")
            return
        point, view, number = self.items[self.index]
        text = f"Checkpoint {point}   ·   Camera {view.camera}   ·   {view.time}"
        if number is not None:
            face = view.detections[number-1]
            text += f"   ·   Face {number}   ·   {face.decision}"
            pair = tuple(sorted((face.student, face.rival))) if face.student and face.rival else ()
            if pair in self.pairs and face.decision == "ambiguous" and not face.flagged:
                text += f"\nClose match with {self.lecture.label(face.rival)} at {self.pairs[pair]} checkpoints. Verify both."
            elif self.lecture.guarded_timing and face.flagged:
                text += "\nPresentation flag. This face did not count toward confirmation."
            else:
                text += "\n" + explain_decision(face.decision, face.flagged)
            if face.flagged and face.student in self.repeated:
                text += f"\nFlagged at {self.repeated[face.student]} checkpoints. Verify in person."
        if view.metrics.get("screening") in ("Partial", "Unavailable"):
            text += "\nPhoto screening incomplete. Verify manually."
        change = self.transitions.get((point, view.camera, number))
        if change:
            text += "\n" + change
        if view.metrics.get("similar_point"):
            text += f"\nLow scene change since checkpoint {view.metrics['similar_point']}. Check the feed."
        self.note.configure(text=text)
        self.caption.configure(text=f"{self.index+1} of {len(self.items)}")
        try:
            photo = preview_image(view, number)
            self.image_area.load(photo)
            for button in self.zoom_tools.winfo_children():
                button.configure(state="normal")
            if number is not None and dark_crop(photo):
                self.original_crop = photo
                self.light.configure(text="Brighten")
                self.light.pack(side="left")
        except (ValueError, OSError, IndexError, Image.DecompressionBombError):
            self.image_area.load(message="Image unavailable. Check the saved report.")
