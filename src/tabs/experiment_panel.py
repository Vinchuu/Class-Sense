"""Read aggregate output only. The experiment runs in its own process."""
import csv
import os
from pathlib import Path
import subprocess
import sys

import customtkinter as ctk
from config import BASE_DIR
from core.experiment_output import verify_run
from tabs.insights import table, note
from ui import font, quiet


class ExperimentPanel(ctk.CTkToplevel):
    def __init__(self, parent):
        super().__init__(parent)
        self.title("ClassSense   /   Research")
        self.geometry("900x620")
        self.transient(parent)
        self.grab_set()
        self.bind("<Escape>", lambda event: self.destroy())
        self.root_dir = Path(BASE_DIR) / "experiments"
        self.app = parent
        self.folder = None
        body = ctk.CTkFrame(self, corner_radius=16, fg_color="#FFFEF9")
        body.pack(fill="both", expand=True, padx=18, pady=16)
        box = ctk.CTkFrame(body, fg_color="transparent")
        box.pack(fill="both", expand=True, padx=20, pady=16)
        top = ctk.CTkFrame(box, fg_color="transparent")
        top.pack(fill="x")
        ctk.CTkLabel(top, text="Decision trials", font=font(22, True)).pack(side="left")
        self.run = ctk.CTkButton(top, text="Run experiments", command=self.start, height=40)
        from ui import keyboard_target
        keyboard_target(self.run).pack(side="right")
        self.open = quiet(top, "Results folder", self.reveal, height=40, state="disabled")
        self.open.pack(side="right", padx=8)
        note(box, "Synthetic trials only. Each row uses the same sessions. These figures do not measure classroom accuracy.")
        selector = ctk.CTkFrame(box, fg_color="transparent")
        selector.pack(fill="x")
        self.mode = ctk.CTkSegmentedButton(selector, values=["Decision rules", "Returning visitors"],
                                            command=self.show_rows, height=34)
        self.mode.set("Decision rules")
        self.mode.pack(side="left")
        self.status = ctk.CTkLabel(selector, text="", anchor="w")
        self.status.pack(side="left", padx=12, fill="x", expand=True)
        self.tables = {}
        footer = ctk.CTkFrame(box, fg_color="transparent")
        footer.pack(side="bottom",fill="x")
        self.summary = table(box, [("Points",55), ("References",110), ("Rule",85), ("F1",65),
                                   ("False marks",94), ("Missed¹",78), ("Review",74)], height=9)
        strip = ctk.CTkFrame(footer, fg_color="#E8F1EB", corner_radius=12)
        strip.pack(fill="x", pady=(6, 0))
        self.detail = ctk.CTkLabel(strip, text="Select a row for counts", font=font(14, True),
                                   text_color="#28554B", height=38)
        self.detail.pack(fill="x")
        self.summary.bind("<<TreeviewSelect>>", self.show_detail)
        note(footer, "¹ Missed includes scripted present students still awaiting review. Review counts all pending cases.")
        self.caption = note(footer, "Paired requires two matches a minute apart. Separated also requires a strong match.")
        self.mode.configure(state="disabled")
        self.refresh()
        if getattr(parent, "experiment_job", None) is not None:
            self.poll()

    def reveal(self):
        if self.folder and self.folder.is_dir():
            os.startfile(self.folder)

    def refresh(self):
        self.status.configure(text="Run a trial to compare repeated captures and incorrect updates.")
        self.folder = None
        self.tables = {}
        self.summary.delete(*self.summary.get_children())
        self.open.configure(state="disabled")
        self.mode.configure(state="disabled")
        self.detail.configure(text="")
        for directory in sorted(self.root_dir.glob("trial-*"), reverse=True):
            if not directory.is_dir():
                continue
            try:
                checked = verify_run(directory)
                self.verification = "Verified" if checked else "Legacy, settings unchecked"
                with (directory/"summary.csv").open(encoding="utf-8-sig", newline="") as stream:
                    rows = list(csv.DictReader(stream))
                values = [(r["checkpoints"], r["gallery"], r["rule"],
                           f"{float(r['f1']):.1%}" if r["f1"] else "N/A", int(r["false_marks"]),
                           int(r["present_review"])+int(r["present_undetected"]),
                           int(r["present_review"])+int(r["absent_review"])) for r in rows]
                if not values:
                    continue
                total = sum(int(rows[0][k]) for k in ("true_marks","false_marks","present_review",
                            "present_undetected","absent_review","absent_undetected"))
            except (OSError, KeyError, TypeError, ValueError, csv.Error):
                self.status.configure(text="Trial verification failed. Check the run folder.")
                return
            self.details = {"Decision rules": rows}
            self.folder = directory
            self.tables = {"Decision rules": (total, values)}
            for title, filename, first in (("Returning visitors", "validation.csv", "visitor_points"),
                                           ("Semester check", "visitors.csv", "gallery"),
                                           ("Photos", "support.csv", "gallery")):
                try:
                    with (directory/filename).open(encoding="utf-8-sig", newline="") as stream:
                        checks = list(csv.DictReader(stream))
                    validation = [(r[first], r["rule"], int(r["false_marks"]),
                                   int(r["present_review"])+int(r["present_undetected"]),
                                   int(r["false_marks_prevented"]), int(r["extra_misses"]),
                                   f"{float(r['recall']):.1%}" if r["recall"] else "N/A") for r in checks]
                    if validation:
                        size = sum(int(checks[0][k]) for k in ("true_marks","false_marks","present_review",
                                  "present_undetected","absent_review","absent_undetected"))
                        self.tables[title] = size, validation
                        self.details[title] = checks
                except (OSError, KeyError, TypeError, ValueError, csv.Error):
                    continue
            self.mode.configure(values=list(self.tables))
            self.mode.configure(state="normal" if len(self.tables)>1 else "disabled")
            if self.mode.get() not in self.tables:
                self.mode.set("Decision rules")
            self.show_rows(self.mode.get())
            self.open.configure(state="normal")
            break

    def show_rows(self, mode):
        if mode not in self.tables:
            return
        total, values = self.tables[mode]
        self.summary.column(0, width=135 if mode in ("Semester check", "Photos") else 65)
        if mode == "Photos":
            labels = ("Profiles", "Support", "False marks", "Missed¹", "Prevented", "Extra misses", "Recall")
            self.caption.configure(text="Compare On with Off in each group. Mixed replaces one photo in eight profiles per roster. Both use paired captures.")
        elif mode == "Semester check":
            labels = ("Visitor records", "Rule", "False marks", "Missed¹", "Prevented", "Extra misses", "Recall")
            self.caption.configure(text="Four distinct visitors return six times. Each row compares against roster-only matching. No visitor is added to attendance.")
        elif mode == "Returning visitors":
            labels = ("Visits", "Rule", "False marks", "Missed¹", "Prevented", "Extra misses", "Recall")
            self.caption.configure(text="Six checkpoints with adaptive references. Prevented and extra misses compare each rule with Standard at the same number of visits.")
        else:
            labels = ("Points", "References", "Rule", "F1", "False marks", "Missed¹", "Review")
            self.caption.configure(text="Paired requires two matches a minute apart. Separated also requires a strong match.")
        for i, label in enumerate(labels):
            self.summary.heading(i, text=label)
        self.summary.delete(*self.summary.get_children())
        self.active_rows = self.details[mode]
        for i, row in enumerate(values):
            self.summary.insert("", "end", iid=str(i), values=row)
        self.summary.selection_set("0")
        self.summary.focus("0")
        self.show_detail()
        self.summary.yview_moveto(0)
        self.status.configure(text=f"{self.verification}   /   {total:,} sessions per row   /   {self.folder.name}")

    def show_detail(self, event=None):
        selected = self.summary.selection()
        if not selected:
            self.detail.configure(text="Select a row for counts")
            return
        row = self.active_rows[int(selected[0])]
        try:
            hits, errors, pending, missed, flagged, clear = (
                int(row[key]) for key in ("true_marks", "false_marks", "present_review",
                                          "present_undetected", "absent_review", "absent_undetected"))
        except (KeyError, ValueError, TypeError):
            self.detail.configure(text="Counts unavailable for this row")
            return
        self.detail.configure(text=f"Present confirmed   {hits:,} / {hits+pending+missed:,}      ·      "
                                   f"Absent marked present   {errors:,} / {errors+flagged+clear:,}      ·      "
                                   f"Awaiting review   {pending+flagged:,}")

    def start(self):
        if getattr(self.app, "camera_active", False):
            self.status.configure(text="End live capture before running CPU experiments.")
            return
        env = dict(os.environ, CLASSSENSE_LIGHT="1", OPENBLAS_NUM_THREADS="1")
        try:
            self.app.experiment_job = subprocess.Popen(
                [sys.executable, "-E", "-s", "-B", "-X", "utf8", str(Path(BASE_DIR)/"scripts"/"experiments.py")],
                cwd=BASE_DIR, env=env, creationflags=subprocess.CREATE_NO_WINDOW)
        except OSError as exc:
            self.status.configure(text=str(exc))
            return
        self.poll()

    def poll(self):
        result = self.app.experiment_job.poll()
        if result is None:
            self.run.configure(state="disabled")
            self.mode.configure(state="disabled")
            self.status.configure(text="Running offline trials. You can close this window and return later.")
            self.after(400, self.poll)
            return
        self.app.experiment_job = None
        self.run.configure(state="normal")
        self.mode.configure(state="normal" if len(self.tables)>1 else "disabled")
        if result:
            self.status.configure(text="Run failed. Launch Run Experiments.cmd for details.")
        else:
            self.refresh()
