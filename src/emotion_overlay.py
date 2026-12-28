"""Aggregate expression display for the smartboard."""
from concurrent.futures import ThreadPoolExecutor
import logging
from pathlib import Path
from time import monotonic
from tkinter import filedialog, messagebox

import customtkinter as ctk
import cv2
import numpy as np
from PIL import Image, ImageSequence

from emotion_detection import EmotionDetection

ASSETS = Path(__file__).resolve().parents[1] / "assets" / "expressions"
logger = logging.getLogger(__name__)


class ExpressionPanel(ctk.CTkFrame):
    def __init__(self, parent, tab):
        super().__init__(parent, fg_color="white", corner_radius=6, border_width=1,
                         border_color="#D9E2DD")
        self.tab = tab
        self.detector = EmotionDetection(tab.app.face_recognition)
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.future = None
        self.generation = 0
        self.next_check = 0
        self.poll_id = None
        self.animation_id = None
        self.frames = []
        self.delays = []
        self.icon_name = None
        self.switch = ctk.CTkSwitch(self, text="Live expressions", command=self.toggle)
        self.switch.pack(anchor="w", padx=12, pady=(10, 4))
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(fill="x", padx=8, pady=4)
        self.icon = ctk.CTkLabel(row, text="", width=66, height=66)
        self.icon.pack(side="left")
        self.empty = ctk.CTkImage(Image.new("RGB", (1, 1), "white"), size=(1, 1))
        content = ctk.CTkFrame(row, fg_color="transparent")
        content.pack(side="left", fill="x", expand=True, padx=5)
        self.title = ctk.CTkLabel(content, text="Off", text_color="#172F2A",
                                  font=ctk.CTkFont(size=16, weight="bold"))
        self.title.pack(anchor="w")
        self.detail = ctk.CTkLabel(content, text="Try a photo below", wraplength=165,
                                   text_color="#536961", justify="left", font=ctk.CTkFont(size=12))
        self.detail.pack(anchor="w")
        self.test = ctk.CTkButton(self, text="Test expression on photo", command=self.choose,
                                 fg_color="#DDF1E7", text_color="#096B53", hover_color="#C1E0D5")
        from ui import keyboard_target
        keyboard_target(self.test).pack(fill="x", padx=10, pady=(2, 10))

    def toggle(self):
        self.reset()
        if self.switch.get():
            self.show("Ready", "Start a lecture or upload a photo")
        else:
            self.show("Off", "Try a photo below")

    def reset(self):
        self.generation += 1
        self.next_check = 0
        self.show("Ready" if self.switch.get() else "Off", "No current capture")

    def choose(self):
        if self.tab.camera_active:
            messagebox.showinfo("Live expressions", "Use the live switch during a lecture.")
            return
        path = filedialog.askopenfilename(filetypes=[("Images", "*.jpg *.jpeg *.png *.bmp")])
        if not path:
            return
        try:
            from core.inputs import load_image
            image = load_image(path)
            if image is None:
                raise ValueError("Cannot read this photo.")
        except (OSError, ValueError, cv2.error) as exc:
            messagebox.showerror("Expression test", str(exc))
            return
        self.submit([image], trial=True)

    def update_live(self, frames):
        if not self.switch.get() or self.future or monotonic() < self.next_check:
            return
        if not frames:
            self.next_check = monotonic() + .5
            self.show("Waiting", "No fresh camera frame")
            return
        self.submit(list(frames.values()))

    def submit(self, frames, trial=False):
        if self.future or (not trial and not self.switch.get()):
            return
        self.test.configure(state="disabled")
        token = self.generation
        if not self.icon_name:
            self.show("Analyzing", "Checking facial expressions...")
        self.future = self.worker.submit(self.detector.analyze, frames)

        def poll():
            self.poll_id = None
            if not self.future.done():
                self.poll_id = self.after(100, poll)
                return
            future, self.future = self.future, None
            self.test.configure(state="normal")
            if token != self.generation:
                return
            self.next_check = monotonic() + 5
            try:
                result = future.result()
            except Exception:
                logger.exception("Expression analysis unavailable")
                self.show("Unavailable", "Check the model in models/expression")
                self.next_check = monotonic() + 60
                return
            prefix = "Photo" if trial else "Face views"
            self.show(result.label, f"{prefix}  /  {result.detail}")

        poll()

    def show(self, label, detail):
        self.title.configure(text=label)
        self.detail.configure(text=detail)
        if label == self.icon_name:
            return
        if self.animation_id is not None:
            self.after_cancel(self.animation_id)
            self.animation_id = None
        self.icon.configure(image=self.empty)
        self.icon_name = None
        self.frames.clear()
        self.delays.clear()
        if label == "Analyzing":
            self.icon.configure(text="…")
            self.icon_name = label
            return
        self.icon.configure(text="")
        path = ASSETS / (label + ".gif")
        if not path.is_file():
            return
        try:
            with Image.open(path) as gif:
                for frame in ImageSequence.Iterator(gif):
                    self.frames.append(ctk.CTkImage(frame.convert("RGB"), size=(66, 66)))
                    self.delays.append(max(20, frame.info.get("duration", 80)))
        except OSError:
            logger.warning("Could not load expression GIF %s", label)
            return
        self.icon_name = label
        self.animate(0)

    def animate(self, index):
        self.icon.configure(image=self.frames[index])
        self.animation_id = self.after(self.delays[index], self.animate, (index + 1) % len(self.frames))

    def destroy(self):
        for timer in (self.animation_id, self.poll_id):
            if timer is not None:
                self.after_cancel(timer)
        self.worker.shutdown(wait=False, cancel_futures=True)
        super().destroy()
