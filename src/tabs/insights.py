"""Teacher review tools for a single stored lecture."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import csv
import gc
from io import BytesIO
from tkinter import ttk, filedialog, messagebox, Misc
from zipfile import ZipFile
from core.inputs import checked_picture, MAX_BYTES, csv_safe
from posixpath import normpath
from xml.etree import ElementTree as ET
import customtkinter as ctk
from ui import OptionMenu
from PIL import Image, ImageDraw

from core.attendance import explain_decision, explain_attendance, Policy
from core.regions import LABELS, summarize, priority, issues, describe, recurring, ADVICE, warning_history, camera_recommendation
from core.analysis import camera_profiles, gallery_advice, compare, evaluation_csv, coverage, weak_regions, model_timings, drift_counts, camera_advice
from tabs.research import meter
from tabs.evidence_image import EvidenceImage
from core.roster import review_match, review_query
from ui import keyboard_target, quiet


def evidence_picture(history, key, view):
    # Older reports include every image in capture order.
    photo = view.get("report_photo", view["position"])
    if photo is not None:
        return picture(history.reports / (key+".docx"), photo)
    with Image.open(BytesIO(history.local_photo(key, view["position"]))) as source:
        return source.convert("RGB")


def picture(path, position):
    """Use the document drawing order, including images deduplicated by Word."""
    with ZipFile(path) as doc:
        def part(name, limit=8 * 1024 * 1024):
            if doc.getinfo(name).file_size > limit:
                raise ValueError("Oversized document part.")
            with doc.open(name) as stream:
                raw = stream.read(limit + 1)
            if len(raw) > limit:
                raise ValueError("Oversized document part.")
            return raw

        def xml(name):
            raw = part(name)
            if b"<!DOCTYPE" in raw.replace(b"\x00", b"").upper():
                raise ValueError("Document type declarations are not supported.")
            return ET.fromstring(raw)

        rels = xml("word/_rels/document.xml.rels")
        targets = {e.get("Id"): e.get("Target") for e in rels}
        drawings = xml("word/document.xml").findall(".//{*}blip")
        key = drawings[position-1].get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed")
        member = normpath("word/" + targets[key])
        if not member.startswith("word/media/"):
            raise ValueError("Invalid image reference.")
        return checked_picture(part(member, MAX_BYTES))


def highlighted_picture(history, key, view, student):
    if view["faces"] is None:
        raise ValueError("Evidence unavailable.")
    img = evidence_picture(history, key, view)
    paint = ImageDraw.Draw(img)
    for name, _, bounds, _ in view["faces"]:
        if name == student:
            paint.rectangle(bounds, outline="#00eaff", width=4)
    return img


class TimelinePreview(EvidenceImage):
    """At most one active read and one queued selection. Tk stays on the UI thread."""
    def __init__(self, parent, history, key):
        super().__init__(parent)
        self.history, self.key = history, key
        self.align_on_paint = False
        self.target = None
        # Dispose cycles left by closed Tk panels on the UI thread. Otherwise
        # Word XML parsing may trigger Tk font finalizers in the photo worker.
        gc.collect(0)
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="timeline")
        self.job = self.timer = self.selection = None
        self.bind("<Destroy>", self.close_preview, add="+")

    def request(self, view, student, target=None):
        identity = (view["position"], student)
        if self.selection == identity:
            return
        initial = self.selection is None
        self.selection = identity
        self.target = target
        self.align_on_paint = False
        self.stop_read()
        self.load(message="Loading photo…")
        # Start the first read during layout. Coalesce rapid changes after that.
        if initial:
            self.read_photo(view, student)
        else:
            self.timer = self.after(45, self.read_photo, view, student)

    def read_photo(self, view, student):
        self.job = self.worker.submit(highlighted_picture, self.history, self.key, view, student)
        self.poll()

    def poll(self):
        if not self.job.done():
            self.timer = self.after(20, self.poll)
            return
        self.timer = None
        job, self.job = self.job, None
        try:
            image = job.result()
        except Exception:
            self.selection = None
            self.load(message="Image unavailable or expired.")
        else:
            self.align_on_paint = bool(self.target)
            self.load(image)

    def paint(self):
        # A fast local read can finish before the canvas receives its first size.
        if self.align_on_paint and min(self.winfo_width(), self.winfo_height()) > 1:
            self.align_on_paint = False
            self.locate()
        super().paint()

    def locate(self):
        """Keep surrounding seats visible and leave ambiguous matches at full frame."""
        if self.photo is None or not self.target:
            return
        left, top, right, bottom = self.target
        if not (0 <= left < right <= self.photo.width and 0 <= top < bottom <= self.photo.height):
            return
        width, height = self.winfo_width(), self.winfo_height()
        if min(width, height) <= 1:
            return
        target_scale = min(width/(5*(right-left)), height/(3*(bottom-top)), 4)
        self.fit()
        factor = target_scale / self.scale()
        if factor > 1:
            self.cx, self.cy = (left+right)/2, (top+bottom)/2
            self.magnify(factor)

    def stop_read(self):
        if self.timer is not None:
            self.after_cancel(self.timer)
            self.timer = None
        if self.job is not None:
            self.job.cancel()
            self.job = None

    def close_preview(self, event):
        self.stop_read()
        self.worker.shutdown(wait=False, cancel_futures=True)
        self.photo = self.rendered = None


def table(parent, columns, height=8):
    frame = ctk.CTkFrame(parent)
    frame.pack(fill="both", expand=True, pady=6)
    widget = ttk.Treeview(frame, show="headings", columns=list(range(len(columns))),
                          height=height, selectmode="browse")
    for i, (heading, width) in enumerate(columns):
        widget.heading(i, text=heading, anchor="w")
        widget.column(i, width=width, minwidth=40)
    bar = ctk.CTkScrollbar(frame, command=widget.yview, width=14)
    widget.configure(yscrollcommand=bar.set)
    bar.pack(side="right", fill="y")
    widget.pack(fill="both", expand=True)
    return widget


def note(parent, text):
    label = ctk.CTkLabel(parent, text=text, text_color="#385849", wraplength=720,
                         justify="left", anchor="w")
    label.pack(fill="x", pady=4)
    return label


class Insights(ctk.CTkToplevel):
    pages = ["Overview", "Coverage", "Compare", "Timeline", "Camera health", "Model", "Trends"]

    def __init__(self, app, key=None, initial_status='All'):
        super().__init__(app)
        self.app = app
        self.title("ClassSense   /   Lecture analysis")
        scale = app._get_window_scaling()
        self.geometry(f"{min(1020,int((app.winfo_screenwidth()-40)/scale))}x{min(730,int((app.winfo_screenheight()-100)/scale))}")
        self.transient(app)
        self.grab_set()
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=20, pady=(14, 10))
        keyboard_target(quiet(top, "Switch lecture", self.switch, height=44)).pack(side="right")
        self.resume_button = quiet(top, "Resume review", self.resume_review, height=44)
        keyboard_target(self.resume_button).pack(side="right", padx=(0, 10))
        self.heading = ctk.CTkLabel(top, text="", font=ctk.CTkFont(size=20, weight="bold"),
                                    anchor="w", wraplength=395, justify="left")
        self.heading.pack(fill="x", expand=True)
        self.stamp = ctk.CTkLabel(top, text="", text_color="#385849", anchor="w")
        self.stamp.pack(fill="x")
        self.nav = ctk.CTkSegmentedButton(self, values=self.pages, command=self.render, height=44)
        self.nav.pack(fill="x", padx=20)
        self.nav.set(self.pages[0])
        self.body = ctk.CTkFrame(self, fg_color="white")
        self.body.pack(fill="both", expand=True, padx=20, pady=16)
        self.bind("<Control-f>", self.find_student)
        self.bind("<BackSpace>", self.back_to_roster)
        self.load(key, initial_status)

    def find_student(self, event):
        if self.key and self.page in ("Overview", "Timeline"):
            if self.page == "Timeline":
                self.render("Overview")
            self.roster_search.focus_set()
            self.roster_search.select_range(0, "end")
            return "break"

    def back_to_roster(self, event=None):
        if self.key and self.page == "Timeline":
            self.render("Overview")
            return "break"

    def restore_row(self):
        # Keep a narrow search intact if the timeline moved outside its results.
        tree = self.roster_table
        iid = str(self.student_index)
        if iid in tree.get_children():
            tree.selection_set(iid)
        if tree.selection():
            iid = tree.selection()[0]
            tree.focus(iid)
            tree.see(iid)
            tree.focus_set()
        else:
            self.roster_search.focus_set()

    def resume_review(self):
        place = self.app.history.review_place(self.key)
        if not place:
            self.resume_button.configure(state="disabled")
            messagebox.showinfo("Review", "The saved place is unavailable or expired.", parent=self)
            return
        student, position = place
        index = next((i for i, row in enumerate(self.rows) if row[1] == student), None)
        views = self.app.history.views(self.key)
        if index is None or not any(v["position"] == position and v["faces"] is not None for v in views):
            messagebox.showinfo("Review", "The saved view is unavailable.", parent=self)
            return
        self.student_index = index
        self.nav.set("Timeline")
        self.render("Timeline", resume=(views, position))

    def switch(self):
        from tabs.lecture_picker import LecturePicker
        LecturePicker(self)

    def load(self, key, initial_status="All"):
        session = self.app.history.session(key)
        for child in self.body.winfo_children():
            child.destroy()
        self.panels = {}
        self.page = None
        self.nav.set("Overview")
        self.initial_status = initial_status
        self.views = None
        self.rows = []
        self.key = None
        self.place = None
        self.resume_button.configure(state="disabled")
        if session is None:
            self.nav.configure(state="disabled")
            self.heading.configure(text="Lecture analysis")
            self.stamp.configure(text="No saved lecture available.")
            return
        self.nav.configure(state="normal")
        self.key, day, start, subject, self.points = session
        self.heading.configure(text=subject)
        self.stamp.configure(text=f"{day}   ·   {start}   ·   #{self.key[-6:]}")
        self.rows = self.app.history.paired(self.key)
        self.place = self.app.history.review_place(self.key)
        if self.place:
            self.resume_button.configure(state="normal")
        self.student_index = 0
        self.render(self.nav.get())

    def render(self, page, resume=None):
        returning = self.page == "Timeline" and page == "Overview"
        self.page = page
        self.nav.set(page)
        # Reuse this lecture's tables, filters and selection. Never retain a
        # photo panel or decrypted face details after leaving the timeline.
        for child in self.body.winfo_children():
            if child in self.panels.values():
                child.pack_forget()
            else:
                child.destroy()
        if page in self.panels:
            self.box = self.panels[page]
            self.box.pack(fill="both", expand=True, padx=16, pady=12)
            if returning:
                self.restore_row()
            return
        self.box = ctk.CTkFrame(self.body, fg_color="transparent")
        self.box.pack(fill="both", expand=True, padx=16, pady=12)
        if page != "Timeline":
            self.panels[page] = self.box
        if page == "Timeline":
            self.timeline(*(resume or (self.app.history.views(self.key), None)))
            return
        if page in ("Coverage", "Camera health", "Model"):
            if self.views is None:
                self.views = self.app.history.views(self.key, include_faces=False)
            if not self.views:
                note(self.box, "This older report has no stored camera measurements. Open its DOCX in Reports.")
                return
        if page == "Compare" and (not self.rows or self.rows[0][2] is None):
            note(self.box, "Comparison is available for lectures processed after this update.")
            return
        {"Overview": self.overview, "Coverage": self.coverage,
         "Compare": self.compare, "Camera health": self.health, "Model": self.model, "Trends": self.trends}[page]()

    def trends(self):
        rows = self.app.history.trends(self.key)
        note(self.box, "Proposed attendance   /   Same subject, term and roster through this lecture")
        note(self.box, "Newest first. The college ERP holds the final record.")
        if not rows:
            note(self.box, "No comparable records available.")
            return
        panel = ctk.CTkScrollableFrame(self.box, fg_color="#F6F5EF", corner_radius=16)
        panel.pack(fill="both", expand=True, pady=8)
        profiles = camera_profiles(self.views if self.views is not None else self.app.history.trend_metrics(self.key))
        if profiles:
            note(panel, "Selected lecture   /   Candidate similarity, including Review. These scores are not probabilities.")
            for camera, counts in sorted(profiles.items()):
                views = counts["views"]
                note(panel, f"Camera {camera}   ·   {counts['matches']/views:.1f} counted students per view over {views} views")
                total = sum(counts[i] for i in range(5))
                if total:
                    for i, label in enumerate(("Below 0.20", "0.20 to <0.40", "0.40 to <0.60", "0.60 to <0.80", "0.80 and above")):
                        meter(panel, "   "+label, "#16715B")(counts[i]/total, f"{counts[i]} / {total}   ")
        cases = self.app.history.recurring_cases([r[0] for r in rows])
        engine = getattr(self.app, "face_recognition", None)
        originals, recent = {}, {}
        if engine is not None and hasattr(engine, "gallery_snapshot"):
            originals, recent, _ = engine.gallery_snapshot()
        settings = getattr(self.app, "settings_manager", None)
        policy = Policy(**(settings.get("recognition_policy") or {})) if settings else Policy()
        alerts = []
        for _, key, _, _, label, _ in self.rows:
            tips = []
            if key in cases:
                review, missing = cases[key]
                tips.append(f"Review {review}, not detected {missing} in {len(rows)} lectures")
            advice = gallery_advice(originals.get(key, ()), recent.get(key, ()), policy)
            if advice:
                tips.append(advice)
            if tips:
                alerts.append((label, "   ·   ".join(tips)))
        if alerts:
            note(panel, "Check the current enrollment and camera view. Repeated unresolved cases do not prove absence.")
            grid = table(panel, [("Student",225),("Evidence and current gallery checks",480)], height=min(len(alerts),6))
            for pair in alerts:
                grid.insert("", "end", values=pair)
        for key, day, start, total, present, review, missing in rows:
            row = ctk.CTkFrame(panel, fg_color="#FFFEF9", corner_radius=12)
            row.pack(fill="x", padx=8, pady=4)
            label = "Selected lecture" if key == self.key else "#" + key[-6:]
            note(row, f"   {day}   {start}     ·     {label}     ·     Review {review}     ·     Not detected {missing}")
            update = meter(row, "   Proposed present", "#16715B")
            update(present/total, f"{present} / {total}   ({present/total:.0%})   ")

    def model(self):
        from core.performance import LIGHT
        from core.analysis import resource_advice
        note(self.box, resource_advice(self.views, LIGHT))
        if any(v.get("strict_timing") for v in self.views):
            note(self.box, "This lecture required a strong match and another match at least 60 seconds apart.")
        elif any(v.get("guarded_timing") for v in self.views):
            note(self.box, "Guarded uses unflagged matches with valid times. One score at least 0.10 above Strong or two matches a minute apart qualify.")
        elif any(v.get("paired_timing") for v in self.views):
            note(self.box, "This lecture required two matches at least 60 seconds apart.")
        note(self.box, "SCRFD detection and ArcFace processing   /   Median milliseconds per image")
        scans = [v for v in self.views if v.get("detail_tiles")]
        if scans:
            elapsed = sum(v.get("detail_ms", 0) for v in scans)
            tiles = sum(v["detail_tiles"] for v in scans)
            extra = sum(v.get("detail_faces", 0) for v in scans)
            note(self.box, f"Dense regions   /   {tiles} extra scans in {len(scans)} images   /   "
                 f"{elapsed/len(scans):.0f} ms per affected image   /   {extra} extra boxes before quality checks")
        timings = list(model_timings(self.views, benchmark=True))
        if timings:
            grid = table(self.box, [("Cam", 50), ("Mode", 90), ("Views", 60), ("Faces", 65),
                                    ("Detect", 85), ("Prep + embed", 130), ("Total", 80), ("Peak", 65),
                                    ("P95", 65), ("Faces/s", 78)], height=3)
            for row in timings:
                grid.insert("", "end", values=row)
            note(self.box, "Faces/s uses embedded crops over total processing time, including ranking and encoding. P95 shows the 95th percentile of total time after 20 views per camera and mode.")
        else:
            note(self.box, "No timing data for this lecture. Practice simulations skip the recognition models.")
        repeated = sum(row[5] >= 2 for row in self.rows)
        single = sum(row[5] == 1 for row in self.rows)
        note(self.box, f"Checkpoint support   /   {self.points} saved checkpoints")
        note(self.box, f"Repeated matches   {repeated}     ·     One checkpoint   {single}     ·     "
             f"No counted match   {len(self.rows)-single-repeated}")
        note(self.box, "Multiple cameras at one checkpoint count once. Repetition alone cannot measure accuracy.")
        engine = getattr(self.app, "face_recognition", None)
        checked, weak = drift_counts((r[1] for r in self.rows), getattr(engine, "originals", {}),
                                     getattr(engine, "recent", {}), .50)
        note(self.box, f"Current gallery   /   {weak} of {checked} approved samples below 0.50 similarity "
             "to every permanent photo." if checked else "Current gallery   /   No comparable approved samples.")
        if weak:
            note(self.box, "Possible appearance drift. Review enrollment photos before approving more samples.")

    def coverage(self):
        by_camera = {}
        for view in self.views:
            by_camera.setdefault(view["camera"], []).append(view)
        if not by_camera:
            note(self.box, "No camera views are available for this lecture.")
            return
        note(self.box, "Select a region for usable views / detections. Browse its warnings by checkpoint. Empty regions cannot confirm empty seats.")
        toolbar = ctk.CTkFrame(self.box, fg_color="transparent")
        toolbar.pack(fill="x", pady=8)
        grid = ctk.CTkFrame(self.box, fg_color="transparent")
        cache = {}
        selected = None
        events = []
        cursor = -1
        summary = ""

        def show(index):
            nonlocal cursor
            if index < -1 or index >= len(events):
                return
            cursor = index
            if index < 0:
                text = summary
            else:
                point, stamp, counts = events[index]
                when = f"Point {point}" if point else "Manual view"
                if stamp:
                    when += f" at {stamp}"
                text = f"{when}   ·   " + describe(selected, counts).replace("\n", "   ·   ")
            detail.configure(text=text)
            back.configure(state="normal" if index > 0 else "disabled")
            forward.configure(state="normal" if index+1 < len(events) else "disabled",
                              text="First warning" if index < 0 else "Next warning")
            reset.configure(state="normal" if index >= 0 else "disabled")
            counter.configure(text=(f"{index+1} / {len(events)}" if index >= 0 else
                                    f"{len(events)} flagged" if events else "—"))

        def draw(value):
            nonlocal selected, events, summary
            camera = int(value.split()[-1])
            if camera not in cache:
                views = by_camera[camera]
                cache[camera] = (weak_regions(views), recurring(views), summarize(views),
                                 coverage(views), warning_history(views))
            regions, repeated, measured, totals, history = cache[camera]
            weak = {cell: (poor, total) for cell, poor, total in regions}
            from core.regions import placement_tip
            placement = placement_tip(by_camera[camera])
            advice = camera_recommendation(camera, repeated)
            if placement and (not advice or "Too small at" in advice):
                advice = placement
            elif placement:
                advice += "\n" + placement
            guidance.configure(text=advice or camera_advice(regions))

            def explain(label):
                nonlocal selected, events, summary
                selected = label
                events = history.get(label, [])
                if label in measured:
                    summary = describe(label, measured[label]).replace("\n", "   ·   ")
                else:
                    seen = totals[LABELS.index(label)][0]
                    summary = (f"{label}   No quality breakdown in this recording." if seen else
                               f"{label}   No faces detected. Check the camera view before drawing conclusions.")
                show(-1)
                for name, cell in cells.items():
                    cell.configure(border_width=2 if name == label else 0)

            for i, (seen, good) in enumerate(totals):
                r, c = divmod(i, 4)
                color = "#F0F3EC" if not seen else "#c5eee0" if good/seen >= .75 else "#ffe4b9"
                text = f"{'ABC'[r]}{c+1}\n{good} / {seen}" if seen else f"{'ABC'[r]}{c+1}\nNo detections"
                if LABELS[i] in repeated:
                    key, (poor, total) = max(repeated[LABELS[i]].items(), key=lambda pair: pair[1][0])
                    color = "#FBDAD2"
                    text += f"\n{ADVICE[key][0].capitalize()} {poor}/{total}"
                elif i in weak:
                    poor, total = weak[i]
                    color = "#FBDAD2"
                    text += f"\nLow quality at {poor}/{total} points"
                name = LABELS[i]
                if issues(measured.get(name, {})):
                    if i not in weak and name not in repeated:
                        color = "#ffe4b9"
                    text = text.replace(name, name+" !", 1)
                cells[name].configure(text=text, fg_color=color, command=lambda key=name: explain(key))
            first = priority({k: measured[k] for k in repeated} or measured)
            if first:
                explain(first)
            else:
                for cell in cells.values():
                    cell.configure(border_width=0)
                selected, events, summary = None, [], "No regional breakdown available for this camera."
                show(-1)

        cells = {}
        for i, name in enumerate(LABELS):
            cell = ctk.CTkButton(grid, text=name, text_color="#1C382E", border_color="#12634F",
                                 hover_color="#DBE6DB", width=100, height=48, corner_radius=10,
                                 font=ctk.CTkFont(size=14, weight="bold"))
            keyboard_target(cell).grid(row=i//4, column=i%4, sticky="nsew", padx=4, pady=4)
            Misc.bind(cell, "<FocusOut>", lambda event, key=name, target=cell:
                      target.configure(border_width=2 if selected == key else 0), add="+")
            cells[name] = cell
        choices = [f"Camera {n}" for n in sorted(by_camera)]
        OptionMenu(toolbar, values=choices, command=draw, height=44, width=136).pack(side="left")
        back = quiet(toolbar, "Previous", lambda: show(cursor-1), width=102, height=44)
        forward = quiet(toolbar, "First warning", lambda: show(cursor+1), width=130, height=44)
        reset = quiet(toolbar, "Summary", lambda: show(-1), width=104, height=44)
        counter = ctk.CTkLabel(toolbar, text="", width=82)
        for control in (back, counter, forward, reset):
            control.pack(side="left", padx=(8,0))
        note(self.box, "Rows run top to bottom. ! marks a warning. Lighting and focus warnings can overlap.")
        detail = note(self.box, "")
        guidance = note(self.box, "")
        grid.pack(fill="both", expand=True)
        for i in range(4):
            grid.columnconfigure(i, weight=1, uniform="x")
        for i in range(3):
            grid.rowconfigure(i, weight=1, uniform="y")
        draw(choices[0])

    def compare(self):
        changed = sum(r[2] != r[3] for r in self.rows)
        note(self.box, f"{changed} of {len(self.rows)} proposals changed with approved updates. Score a separate roll call. A Review counts as no positive mark. FP means a false mark and FN a missed present student.")
        actions = ctk.CTkFrame(self.box, fg_color="transparent")
        actions.pack(fill="x", pady=8)
        summary = note(self.box, "Enter Present or Absent in the actual column. The comparison uses the stored predictions.")
        plots = ctk.CTkFrame(self.box, fg_color="#F6F5EF", corner_radius=14)
        report = None

        def save_results():
            if not report:
                return
            path = filedialog.asksaveasfilename(parent=self, defaultextension=".csv",
                                                initialfile="attendance_metrics.csv", filetypes=[("CSV","*.csv")])
            if path:
                try:
                    with open(path, "x", encoding="utf-8", newline="") as output:
                        output.write(report)
                except FileExistsError:
                    messagebox.showerror("Metrics", "Choose a new file name to preserve existing data.", parent=self)
                except OSError as exc:
                    messagebox.showerror("Metrics", str(exc), parent=self)

        def export():
            nonlocal report
            path = filedialog.asksaveasfilename(parent=self, defaultextension=".csv",
                                                initialfile="roll_call.csv", filetypes=[("CSV","*.csv")])
            if not path:
                return
            try:
                with open(path,"w",encoding="utf-8-sig",newline="") as file:
                    writer = csv.writer(file)
                    writer.writerow(["session","student","actual","division_roll_name"])
                    for row in self.rows:
                        writer.writerow([row[0], row[1], "", csv_safe(row[4])])
                plots.pack_forget()
                report = None
                download.configure(state="disabled")
                summary.configure(text="Template saved. Fill in actual using Present or Absent. Keep the other columns unchanged.")
            except OSError as exc:
                messagebox.showerror("Template",str(exc),parent=self)
        def score():
            nonlocal report
            path = filedialog.askopenfilename(parent=self,filetypes=[("CSV","*.csv")])
            if not path:
                return
            try:
                report = None
                download.configure(state="disabled")
                results = compare(self.rows,path,breakdown=True)
                report = evaluation_csv(results)
                download.configure(state="normal")
                for child in plots.winfo_children():
                    child.destroy()
                for label, (p, r, fp, _, _, tp, positives, *_), color in zip(("Originals", "Adaptive"), results, ("#586E83", "#16715B")):
                    for metric, value, total in (("Precision", p, tp+fp), ("Recall", r, positives)):
                        update = meter(plots, f"   {label}   {metric}", color)
                        update(tp/total if total else 0, f"{tp}/{total}   {value}    ")
                plots.pack(fill="x", before=t.master)
                lines = []
                for name, (_, _, fp, miss, review, tp, _, tn, pending, _) in zip(("Originals", "Adaptive"), results):
                    denominator = 2*tp + fp + miss
                    f1 = f"{2*tp/denominator:.1%}" if denominator else "N/A"
                    lines.append(f"{name}   ·   F1 {f1}   ·   TP {tp}   FP {fp}   TN {tn}   FN {miss}   ·   Review {review} ({pending} present)")
                summary.configure(text="\n".join(lines))
            except (OSError, ValueError, csv.Error) as exc:
                plots.pack_forget()
                summary.configure(text="Check the CSV and score it again.")
                messagebox.showerror("Check roll call",str(exc),parent=self)
        ctk.CTkButton(actions,text="Export roll call",command=export).pack(side="left")
        ctk.CTkButton(actions,text="Score completed CSV",command=score).pack(side="left",padx=8)
        download = quiet(actions, "Save metrics", save_results, state="disabled", height=36)
        keyboard_target(download).pack(side="left")
        t = table(self.box,[("Student",330),("Originals only",125),("With updates",125)])
        for r in sorted(self.rows,key=lambda r:r[2]==r[3]):
            t.insert("","end",values=(r[4],r[2],r[3]))

    def timeline(self, views, position=None):
        if not self.rows or all(v["faces"] is None for v in views):
            if self.rows:
                note(self.box, self.rows[self.student_index][4])
            if views and all(view.get("evidence_expired") for view in views):
                note(self.box, "The 15-day evidence period has ended. Individual photos and face matches are unavailable.")
            else:
                note(self.box, "Individual evidence is missing or unreadable under this Windows account.")
            note(self.box, "Missing evidence does not establish absence. Check the original faculty report if available. Confirm any correction in the college ERP.")
            return
        controls = ctk.CTkFrame(self.box, fg_color="transparent")
        controls.pack(fill="x", pady=4)
        def select_view(row):
            iid = str(row)
            t.focus(iid)
            t.selection_set(iid)
            t.see(iid)

        def jump(direction):
            hits = list(index.get(self.rows[self.student_index][1], {}))
            if not hits:
                return
            current = int(t.selection()[0]) if t.selection() else -1
            if direction > 0:
                chosen = next((i for i in hits if i > current), hits[0])
            else:
                chosen = next((i for i in reversed(hits) if i < current), hits[-1])
            select_view(chosen)

        buttons = []
        for title, delta in (("Next match", 1), ("Previous match", -1)):
            button = quiet(controls, title, lambda d=delta: jump(d), height=44, width=134)
            keyboard_target(button).pack(side="right", padx=(8, 0))
            buttons.append(button)
        scale = self.box._get_widget_scaling()
        ttk.Style(self).configure("Student.TCombobox", padding=round(6*scale),
                                  foreground="#183B33", fieldbackground="#FFFEF9", arrowsize=round(16*scale))
        selector = ttk.Combobox(controls, values=[r[4] for r in self.rows], state="readonly",
                                style="Student.TCombobox", font=("Segoe UI", -round(14*scale)))
        selector.pack(fill="x", pady=6)
        selector.current(self.student_index)
        pending = [i for i, row in enumerate(self.rows) if row[3] in ("Review", "Not detected")]
        def next_pending():
            if pending:
                target = next((i for i in pending if i > self.student_index), pending[0])
                selector.current(target)
                populate()

        review = ctk.CTkFrame(self.box, fg_color="transparent")
        review.pack(fill="x", pady=(0, 4))
        advance = quiet(review, "Next to check", next_pending, width=134, height=44)
        back = quiet(review, "Back to roster", self.back_to_roster, width=128, height=44)
        keyboard_target(back).pack(side="right", padx=(8, 0))
        keyboard_target(advance).pack(side="right", padx=(8, 0))
        summary = ctk.CTkLabel(review, text="", text_color="#385849", wraplength=510,
                               justify="left", anchor="w")
        summary.pack(side="left", fill="x", expand=True)
        panel = ctk.CTkFrame(self.box, fg_color="transparent")
        panel.pack(fill="both", expand=True)
        panel.columnconfigure(0, weight=4, uniform="timeline")
        panel.columnconfigure(1, weight=5, uniform="timeline")
        panel.rowconfigure(0, weight=1)
        left = ctk.CTkFrame(panel, fg_color="transparent")
        left.grid(row=0, column=0, sticky="nsew")
        t = table(left, [("Point", 48), ("Time", 80), ("Cam", 46), ("Face / decision", 155)])
        t.configure(style="SavedReview.Treeview")
        t.tag_configure("matched", foreground="#12634F")
        def selected_place():
            if t.selection():
                view = views[int(t.selection()[0])]
                if view["faces"] is not None:
                    return self.rows[self.student_index][1], view["position"]

        def toggle_place():
            place = selected_place()
            if not place:
                return
            try:
                if place == self.place:
                    self.app.history.clear_place(self.key)
                    self.place = None
                else:
                    self.app.history.save_place(self.key, *place)
                    self.place = place
            except Exception as error:
                messagebox.showerror("Cannot update saved place", str(error), parent=self)
                return
            self.resume_button.configure(state="normal" if self.place else "disabled")
            show()

        actions = ctk.CTkFrame(left, fg_color="transparent")
        actions.pack(side="bottom", before=t.master, fill="x", pady=(0, 6))
        marker = quiet(actions, "Save place", toggle_place, height=44)
        keyboard_target(marker).pack(side="left", fill="x", expand=True)

        def change_camera():
            if t.selection():
                target = alternate.get(int(t.selection()[0]))
                if target is not None:
                    select_view(target)

        angle = quiet(actions, "Other camera", change_camera, height=44, width=130, state="disabled")
        right = ctk.CTkFrame(panel, fg_color="transparent")
        right.grid(row=0, column=1, sticky="nsew", padx=(12, 0))
        toolbar = ctk.CTkFrame(right, fg_color="transparent")
        toolbar.pack(side="bottom", fill="x", pady=6)
        caption = ctk.CTkLabel(toolbar, text="")
        caption.pack(side="left")
        explanation = note(right, "")
        explanation.configure(wraplength=375)
        preview = TimelinePreview(right, self.app.history, self.key)
        preview.pack(fill="both", expand=True, pady=(6, 0))
        for text, action in (("+", lambda: preview.magnify(2)), ("Fit", preview.fit),
                             ("−", lambda: preview.magnify(.5))):
            keyboard_target(quiet(toolbar, text, action, width=44, height=44)).pack(side="right", padx=2)

        locate = keyboard_target(quiet(toolbar, "Locate", preview.locate, width=76, height=44))
        locate.pack(side="right", padx=2)

        # Build the per-student lookup once, even for large overlapping camera views.
        index, checkpoints = {}, {}
        for i, view in enumerate(views):
            t.insert("", "end", iid=str(i), values=(view["point"], view["time"], view["camera"], ""))
            if view["faces"] is not None and view["point"] is not None:
                checkpoints.setdefault(view["point"], []).append(i)
            for number, face in enumerate(view["faces"] or [], 1):
                if face[0]:
                    index.setdefault(face[0], {}).setdefault(i, []).append(number)

        def face_label(view, number):
            _, decision, _, flagged = view["faces"][number-1]
            return f"{number} / {decision}" + (" • check photo" if flagged else "")

        # Use the same camera as the flagged view. Never link to expired evidence.
        available = {(v["camera"], v["point"]): i for i, v in enumerate(views)
                     if v["faces"] is not None and v["point"] is not None}
        related = {}
        for i, view in enumerate(views):
            prior = available.get((view["camera"], view.get("similar_point")))
            if prior is not None and prior < i and view["faces"] is not None:
                related[i] = prior
        comparing = None

        def compare():
            nonlocal comparing
            if not t.selection():
                return
            current = int(t.selection()[0])
            if comparing and comparing[1] == current:
                target = comparing[0]
                comparing = None
            elif current in related:
                target = related[current]
                comparing = (current, target)
            else:
                return
            select_view(target)

        compare_button = quiet(left, "Compare earlier view", compare, height=44)
        keyboard_target(compare_button)
        alternate = {}
        for group in checkpoints.values():
            for offset, source in enumerate(group):
                for target in group[offset+1:] + group[:offset]:
                    if views[target]["camera"] != views[source]["camera"]:
                        alternate[source] = target
                        break
        if alternate:
            keyboard_target(angle).pack(side="right", padx=(8, 0))

        def show(event=None):
            nonlocal comparing
            if not t.selection():
                return
            current = int(t.selection()[0])
            view = views[current]
            if comparing and current != comparing[1]:
                comparing = None
            if comparing or current in related:
                target = comparing[0] if comparing else related[current]
                label = "Return to" if comparing else "Low scene change · Compare with"
                compare_button.configure(text=f"{label} checkpoint {views[target]['point']}")
                compare_button.pack(side="bottom", before=t.master, fill="x", pady=(0, 4))
            else:
                compare_button.pack_forget()
            angle.configure(state="normal" if current in alternate else "disabled")
            marker.configure(text="Clear saved place" if self.place and selected_place() == self.place else "Save place",
                             state="normal" if selected_place() else "disabled")
            photo = view.get("report_photo", view["position"])
            caption.configure(text=f"Report photo {photo}" if photo else "Local evidence")
            student = self.rows[self.student_index][1]
            numbers = index.get(student, {}).get(current, ())
            if numbers:
                decision = view["faces"][numbers[0]-1][1] if len(numbers) == 1 else "conflict"
                flagged = any(view["faces"][n-1][3] for n in numbers)
                reason = ("Presentation flag. This face did not count toward confirmation."
                          if flagged and view.get("guarded_timing") and len(numbers) == 1
                          else explain_decision(decision, flagged))
            elif view["faces"] is None:
                reason = "The evidence for this view is unavailable."
            else:
                reason = "No match in this view. This does not establish absence."
            if numbers:
                heading = "Face " if len(numbers) == 1 else "Faces "
                reason = f"Checkpoint {view['point']} · Camera {view['camera']} · {heading}{', '.join(map(str, numbers))}\n{reason}"
            explanation.configure(text=reason)
            target = view["faces"][numbers[0]-1][2] if len(numbers) == 1 else None
            preview.request(view, student, target)
            locate.configure(state="normal" if target else "disabled")

        def populate(event=None, restore=None):
            nonlocal comparing
            comparing = None
            self.student_index = selector.current()
            matches = index.get(self.rows[self.student_index][1], {})
            for button in buttons:
                button.configure(state="normal" if matches else "disabled")
            first = next(iter(matches), 0)
            if restore is not None:
                first = next(i for i, view in enumerate(views) if view["position"] == restore)
            for i, view in enumerate(views):
                detail = ", ".join(face_label(view, n) for n in matches.get(i, ()))
                detail = detail or ("Unavailable" if view["faces"] is None else "No match")
                tags = ("matched",) if i in matches else ()
                t.item(str(i), values=(view["point"], view["time"], view["camera"], detail), tags=tags)
            status = self.rows[self.student_index][3]
            advance.configure(state="normal" if any(i != self.student_index for i in pending) else "disabled")
            if self.student_index in pending:
                status += f"   ·   Case {pending.index(self.student_index)+1} of {len(pending)}"
            points = len({views[i]["point"] for i in matches})
            detail = (f"Candidate views {len(matches)}   ·   Checkpoints {points}" if matches else
                      "No candidate found. Check the photos manually.")
            row = self.rows[self.student_index]
            reason = explain_attendance(row[3], row[5], strict=views[0].get("strict_timing"),
                                        paired=views[0].get("paired_timing"), guarded=views[0].get("guarded_timing"),
                                        solo=views[0].get("solo_threshold")) if "paired_timing" in views[0] else f"Counted checkpoints {row[5]}"
            summary.configure(text=f"{status}   ·   {detail}\n{reason}")
            select_view(first)
            show()

        selector.bind("<<ComboboxSelected>>", populate)
        t.bind("<<TreeviewSelect>>", show)
        def shortcut(action):
            def run(event):
                action()
                return "break"
            return run

        # Keep letter keys local to the photo list so the student selector
        # can still use native type-ahead and search fields accept text.
        t.bind("<Key-n>", shortcut(advance.invoke))
        t.bind("<Key-a>", shortcut(change_camera))
        t.bind("<Left>", shortcut(lambda: jump(-1)))
        t.bind("<Right>", shortcut(lambda: jump(1)))
        populate(restore=position)
        t.focus_set()

    def health(self):
        flagged = sum(v.get("flagged", 0) for v in self.views)
        checked = sum(v.get("checked", 0) for v in self.views)
        dup = sum(bool(v.get("duplicates")) for v in self.views)
        scope = str(dup) if all("duplicates" in v for v in self.views) else "unavailable"
        note(self.box, f"Views with duplicate candidates   {scope}     ·     Presentation flags   {flagged} of {checked} checks")
        overlaps = [v["camera_overlap"] for v in self.views if "camera_overlap" in v]
        if overlaps:
            shared = sum(item["shared"] for item in overlaps)
            unique = sum(item["unique"] for item in overlaps)
            extra = sum(item["redundant"] for item in overlaps)
            note(self.box, f"Camera overlap across {len(overlaps)} checkpoints   ·   "
                 f"{shared} shared matches, {unique-shared} on one camera only. "
                 f"{extra} extra sightings counted once with the original match.")
        repeated = sum(len(v.get("duplicate_feeds", ())) for v in self.views)
        if repeated:
            note(self.box, f"Repeated views across cameras skipped   {repeated}   ·   Check the camera source settings.")
        controls = ctk.CTkFrame(self.box, fg_color="transparent")
        controls.pack(fill="x", pady=4)
        detail = ctk.CTkLabel(controls, text="Select a row for full diagnostics.", anchor="w",
                              justify="left", wraplength=410, text_color="#385849")
        detail.pack(side="left", fill="x", expand=True)
        note(self.box, "Brightness runs from 0 to 255. Detail is Laplacian variance. Low detail can reflect the scene or focus. Photo flags require a teacher check.")
        note(self.box, "Stability estimates how similar a face embedding is to a clear view (0–1). It is experimental and does not establish identity.")
        if any(v.get("roster_check") for v in self.views):
            conflicts = sum(v.get("roster_conflicts", 0) for v in self.views)
            note(self.box, f"Semester check   /   {conflicts} face observations held for review")
        covered = sum(v.get("retries_covered",0) for v in self.views)
        skipped = sum(v.get("masked_low_detail", 0) for v in self.views)
        if skipped:
            note(self.box, f"Masked retry skipped for {skipped} faces with too little eye detail. Check another angle.")
        if covered:
            confirmed = sum(v.get("supported_covered",0) for v in self.views)
            note(self.box, f"Masked retry   /   {covered} retries   /   {confirmed} supported candidates")
        detail_runs = sum(v.get("retries_detail", 0) for v in self.views)
        if detail_runs:
            supported = sum(v.get("supported_detail", 0) for v in self.views)
            note(self.box, f"Dim or small faces   /   {detail_runs} retries   /   {supported} supported candidates")
        retry_count = sum(v.get("retries_mirror",0) for v in self.views)
        if any(v.get("mirror_enabled") for v in self.views):
            supported = sum(v.get("supported_mirror",0) for v in self.views)
            note(self.box, f"Mirrored ArcFace   /   {retry_count} retries   /   {supported} supported candidates")
        t = table(self.box,[("Point",46),("Cam",40),("Resolution",96),("FPS",48),("Retries",54),("Light",52),("Detail",57),
                            ("Stability",65),("Flags / tested",100),("Diagnostics",205)])

        def open_view(event=None):
            if not t.selection():
                return
            position = int(t.selection()[0])
            views = self.app.history.views(self.key)
            if not any(view["position"] == position for view in views):
                detail.configure(text="This view is no longer available.")
                return
            self.nav.set("Timeline")
            self.render("Timeline", resume=(views, position))

        open_button = keyboard_target(quiet(controls, "View evidence", open_view, height=44, state="disabled"))
        open_button.pack(side="right")
        t.bind("<Return>", open_view)
        t.bind("<Double-1>", open_view)
        flagged_positions = [str(v["position"]) for v in self.views if v.get("similar_point")]
        if flagged_positions:
            def filter_views():
                t.selection_set([])
                t.focus("")
                t.set_children("", *(flagged_positions if filtered.get() else
                                     [str(v["position"]) for v in self.views]))
                t.yview_moveto(0)
                detail.configure(text="Select a row for full diagnostics.")
                open_button.configure(state="disabled")
            filtered = ctk.CTkCheckBox(controls, text=f"Low change ({len(flagged_positions)})",
                                       command=filter_views)
            filtered.pack(side="right", padx=8)

        def show_diagnostics(event):
            open_button.configure(state="normal" if t.selection() else "disabled")
            if t.selection():
                row = t.item(t.selection()[0], "values")
                detail.configure(text=f"Checkpoint {row[0]}   ·   Camera {row[1]}   ·   {row[-1]}")
        t.bind("<<TreeviewSelect>>", show_diagnostics)
        for v in self.views:
            warnings = list(v.get("duplicate_feeds", ())) + list(v.get("warnings",[]))
            if v.get("weak_support"):
                warnings.insert(0, f"Weak photo support {v['weak_support']}")
            if v.get("roster_conflicts"):
                warnings.insert(0, f"Roster conflicts {v['roster_conflicts']}")
            if v.get("duplicates"):
                warnings.insert(0, f"Duplicate candidates {v['duplicates']}")
            if v.get("missing"):
                warnings.append("Unavailable cameras " + v["missing"])
            if v.get("screening") != "Checked":
                warnings.append(v.get("screening","No check"))
            t.insert("","end",iid=str(v["position"]),values=(v["point"],v["camera"],v.get("resolution","-"),"-" if v.get("fps") is None else v["fps"],v.get("retries","-"),v.get("light","-"),
                v.get("detail","-"),v["stability"] if v.get("stability") is not None else "-",f'{v.get("flagged",0)} / {v.get("checked",0)}',", ".join(warnings) or "OK"))

    def overview(self):
        counts = Counter(r[3] for r in self.rows)
        count = self.app.history.view_count(self.key)
        note(self.box, f"{len(self.rows)} roster entries   /   {self.points} checkpoints   /   {count} stored camera views")
        for status, color in (("Present","#12826a"),("Review","#ce8426"),("Not detected","#597963")):
            note(self.box, f"{status}   {counts[status]}   ({counts[status]/max(1,len(self.rows)):.1%})")
            bar = ctk.CTkProgressBar(self.box, progress_color=color, fg_color="#E9EEE3", height=10)
            bar.pack(fill="x")
            bar.set(counts[status]/max(1,len(self.rows)))
        filters = ctk.CTkFrame(self.box,fg_color="transparent")
        filters.pack(fill="x",pady=(16,2))
        search = ctk.CTkEntry(filters, placeholder_text="Name, =001 or @A", height=44)
        search.pack(side="left",fill="x",expand=True)
        t = table(self.box,[("Student",370),("Observations",110),("Proposed status",135)])
        ttk.Style(self).configure("SavedReview.Treeview", rowheight=round(44*self.box._get_widget_scaling()))
        t.configure(style="SavedReview.Treeview")
        self.roster_search, self.roster_table = search, t
        def inspect(event=None):
            if not t.selection():
                return
            self.student_index = int(t.selection()[0])
            self.nav.set("Timeline")
            self.render("Timeline")

        # Keep the roster in Tk and change only the visible row IDs on a search.
        labels = []
        for index, row in enumerate(self.rows):
            labels.append((str(index), row[4].casefold(), row[3], row[5], row[2]))
            t.insert("", "end", iid=str(index), values=(row[4], f"{row[5]} / {self.points}", row[3]))
        previous = None

        def refresh(event=None):
            nonlocal previous
            query, status = review_query(search.get()), mode.get()
            if previous == (query, status):
                return
            previous = query, status
            visible = [iid for iid, name, result, hits, original in labels if review_match(name, query) and
                       (status in ("All", result) or (status == "Needs review" and result != "Present")
                        or (status == "Review (1 hit)" and result == "Review" and hits == 1)
                        or (status == "Present (1–2 hits)" and result == "Present" and 1 <= hits <= 2)
                        or (status == "Update changed" and original is not None and original != result))]
            selected = t.selection()
            if selected and (selected[0] not in visible or (any(query[1:]) and len(visible) != 1)):
                t.selection_remove(*selected)
                t.focus("")
                inspect_button.configure(state="disabled")
            t.set_children("", *visible)
            if len(visible) == 1 and any(query[1:]):
                t.selection_set(visible[0])
            if t.selection():
                t.see(t.selection()[0])
            elif t.yview()[0] > 0:
                t.yview_moveto(0)

        inspect_button = quiet(filters, "View evidence", inspect, height=44, state="disabled")
        keyboard_target(inspect_button).pack(side="right")
        mode = OptionMenu(filters,height=44,values=["All","Needs review","Present","Review","Not detected","Present (1–2 hits)","Review (1 hit)","Update changed"],command=refresh)
        mode.set(self.initial_status)
        self.initial_status = "All"
        mode.pack(side="right",padx=8)
        t.bind("<<TreeviewSelect>>", lambda event: inspect_button.configure(
            state="normal" if t.selection() else "disabled"))
        t.bind("<Return>", inspect)
        t.bind("<Double-1>", inspect)
        def open_unique(event):
            refresh()
            matches = t.get_children()
            if len(matches) == 1:
                t.selection_set(matches[0])
                inspect()
            return "break"

        def focus_row(event):
            refresh()
            matches = t.get_children()
            if matches:
                iid = (t.selection() or matches)[0]
                t.focus(iid)
                t.selection_set(iid)
                t.see(iid)
                t.focus_set()
            return "break"

        def cycle_filter(direction):
            values = mode.cget("values")
            mode.set(values[(values.index(mode.get()) + direction) % len(values)])
            refresh()
            search.focus_set()
            return "break"

        for widget in (search, t):
            widget.bind("<Alt-Down>", lambda event: cycle_filter(1))
            widget.bind("<Alt-Up>", lambda event: cycle_filter(-1))
        search.bind("<Down>", focus_row)
        search.bind("<Return>", open_unique)
        search.bind("<KeyRelease>",refresh)
        for action in ("<<Paste>>", "<<Cut>>"):
            search.bind(action, lambda event: search.after_idle(refresh))
        refresh()
