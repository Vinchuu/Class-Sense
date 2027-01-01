"""Offline comparisons from the bundled Day 20 experiments."""
import csv
from hashlib import sha256
import json
from pathlib import Path

import customtkinter as ctk

from tabs.insights import note, table
from ui import font, quiet

RESEARCH = Path(__file__).resolve().parents[2] / "research"


def scores(root):
    archive = root / "day20-v1"
    manifest = json.loads((archive / "manifest.json").read_bytes())
    data = (archive / "scores.csv").read_bytes()
    if (sha256(data).hexdigest() != manifest["files"]["scores.csv"]
            or sha256((root / "day20-v1.json").read_bytes()).hexdigest() != manifest["lock"]):
        raise ValueError("Day 20 checksum mismatch")
    return list(csv.DictReader(data.decode("utf8").splitlines()))


class TrialDashboard(ctk.CTkToplevel):
    def __init__(self, parent):
        super().__init__(parent)
        self.title("ClassSense   /   Research results")
        self.geometry("810x600")
        self.transient(parent)
        self.grab_set()
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", self.close)
        body = ctk.CTkScrollableFrame(self, fg_color="#FFFEF9", corner_radius=16)
        body.pack(fill="both", expand=True, padx=14, pady=14)
        bar = ctk.CTkFrame(body, fg_color="transparent")
        bar.pack(fill="x", padx=14, pady=10)
        ctk.CTkLabel(bar, text="Day 20   /   Simulated attendance", font=font(21, True)).pack(side="left")
        quiet(bar, "Back", self.close).pack(side="right")
        note(body, "Frozen comparison  ·  4,800 present and 1,200 absent per rule. "
             "Recall is the share of present students marked automatically.")
        self.mode = ctk.CTkSegmentedButton(body, values=["All cameras", "Camera outage"],
                                           command=self.refresh)
        self.mode.set("All cameras")
        self.mode.pack(pady=6)
        self.results = table(body, [("Rule", 130), ("False marks", 110), ("Correct", 95),
                                    ("Recall", 90), ("Present in review", 145), ("Unseen", 80)], 2)
        self.refresh("All cameras")
        note(body, "Repeated visitors  ·  Separate simulation with 2,400 present and 600 absent. "
             "Each pair compares the old tie check with the new margin check in Guarded mode.")
        self.visitors = table(body, [("Visitor enrollment", 155), ("Ref. weight", 100),
                                     ("False marks", 115), ("Correct marks", 135), ("Present in review", 145)], 6)
        try:
            entries = json.loads((RESEARCH / "visitor-margin.json").read_bytes())
            rows = {(v["gallery"], v["reference_weight"], v["rule"]): v for v in entries}
            for weight in (.8, .92):
                for group in ("Unregistered", "Half enrolled", "All enrolled"):
                    pair = [rows[group, weight, rule] for rule in ("Guarded tie", "Guarded margin")]
                    values = [" → ".join(str(v[key]) for v in pair)
                              for key in ("false_marks", "true_marks", "present_review")]
                    self.visitors.insert("", "end", values=(group, weight, *values))
        except (ValueError, OSError, KeyError, TypeError):
            self.visitors.delete(*self.visitors.get_children())
            note(body, "Visitor comparison unavailable.")
        note(body, "The semester check needs an enrolled visitor to find a conflict. "
             "These simulations do not measure classroom accuracy.")

        note(body, "Camera disagreement  ·  1,600 present and 400 absent. "
             "Same simulated students and views, with ten late arrivals per lecture.")
        self.cameras = table(body, [("Camera rule", 185), ("False marks", 115), ("Correct", 100),
                                    ("Present in review", 145), ("Unseen", 90)], 3)
        data = {}
        try:
            data = json.loads((RESEARCH / "attendance-regression.json").read_bytes())
            for key, label in (("single_camera", "One camera"), ("two_cameras", "Two cameras"),
                               ("reconciled", "Two with conflict check")):
                row = data[key]
                self.cameras.insert("", "end", values=(label, row["false_marks"], row["true_marks"],
                                                      row["present_review"], row["present_undetected"]))
        except (ValueError, OSError, KeyError, TypeError):
            self.cameras.delete(*self.cameras.get_children())
            note(body, "Camera comparison unavailable.")

        note(body, "Guarded with the camera conflict check   ·   Simulated outcomes by actual attendance")
        self.matrix = table(body, [("Actual", 150), ("Marked present", 155), ("In review", 140),
                                   ("Undetected", 140)], 2)
        try:
            counts = data["reconciled"]
            for actual, field in (("present", "true_marks"), ("absent", "false_marks")):
                self.matrix.insert("", "end", values=(actual.title(), counts[field],
                                   counts[actual+"_review"], counts[actual+"_undetected"]))
        except (KeyError, TypeError):
            self.matrix.delete(*self.matrix.get_children())
            note(body, "Outcome matrix unavailable.")

        note(body, "Day 21   ·   Similarity to one clean portrait with known half-pixel offsets. "
             "The four simulated observations share a source. Live matching is unchanged.")
        self.reconstruction = table(body, [("Crop width", 130), ("Single mean", 140),
                                            ("Single best", 140), ("Four frames", 150)], 5)
        try:
            for row in json.loads((RESEARCH / "reconstruction.json").read_bytes()):
                self.reconstruction.insert("", "end", values=(f"{row['width']} px", *(
                    f"{row[k]:.4f}" for k in ("single_mean", "single_best", "reconstructed"))))
        except (ValueError, OSError, KeyError, TypeError):
            self.reconstruction.delete(*self.reconstruction.get_children())
            note(body, "Reconstruction comparison unavailable.")

    def refresh(self, mode):
        self.results.delete(*self.results.get_children())
        try:
            for row in scores(RESEARCH):
                if row["outage"] == str(mode == "Camera outage"):
                    self.results.insert("", "end", values=(
                        row["rule"], row["false_marks"], row["true_marks"], f"{float(row['recall']):.2%}",
                        row["present_review"], row["present_undetected"]))
        except (ValueError, OSError, KeyError, TypeError, csv.Error):
            self.results.delete(*self.results.get_children())
            self.results.insert("", "end", values=("Unavailable",))

    def close(self, event=None):
        self.destroy()
        self.master.grab_set()
        self.master.focus_set()
