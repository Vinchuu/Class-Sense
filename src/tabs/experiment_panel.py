"""Read aggregate output only. The experiment runs in its own process."""
import csv
import os
from pathlib import Path
import subprocess
import sys

import customtkinter as ctk
from config import BASE_DIR
from tabs.insights import table, note
from ui import font, quiet


class ExperimentPanel(ctk.CTkToplevel):
    def __init__(self, parent):
        super().__init__(parent)
        self.title("ClassSense   /   Research")
        self.geometry("900x620")
        self.transient(parent)
        self.grab_set()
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
        self.run.pack(side="right")
        self.open = quiet(top, "Results folder", self.reveal, height=40, state="disabled")
        self.open.pack(side="right", padx=8)
        note(box, "Synthetic trials only. Each row uses the same sessions. These figures do not measure classroom accuracy.")
        self.status = note(box, "")
        footer = ctk.CTkFrame(box, fg_color="transparent")
        footer.pack(side="bottom",fill="x")
        self.summary = table(box, [("Points",55), ("References",110), ("Rule",85), ("F1",65),
                                   ("False marks",94), ("Missed¹",78), ("Review",74)], height=9)
        note(footer, "¹ Missed includes scripted present students still awaiting review. Review counts all pending cases.")
        note(footer, "Separated requires a strong match and another qualifying point at least a minute apart. Wrong updates swaps one in five recent samples.")
        note(footer, "Open report.html in the results folder for confusion matrices and masked retry tests.")
        self.refresh()
        if getattr(parent, "experiment_job", None) is not None:
            self.poll()

    def reveal(self):
        if self.folder and self.folder.is_dir():
            os.startfile(self.folder)

    def refresh(self):
        self.status.configure(text="Run a trial to compare repeated captures and incorrect updates.")
        for directory in sorted(self.root_dir.glob("trial-*"), reverse=True):
            if not (directory/"report.html").is_file():
                continue
            try:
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
                continue
            self.folder = directory
            self.summary.delete(*self.summary.get_children())
            for row in values:
                self.summary.insert("", "end", values=row)
            self.status.configure(text=f"{total:,} student sessions per row   /   {directory.name}")
            self.open.configure(state="normal")
            break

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
            self.status.configure(text="Running offline trials. You can close this window and return later.")
            self.after(400, self.poll)
            return
        self.app.experiment_job = None
        self.run.configure(state="normal")
        if result:
            self.status.configure(text="Run failed. Launch Run Experiments.cmd for details.")
        else:
            self.refresh()
