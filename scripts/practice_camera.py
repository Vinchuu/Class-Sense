"""Day 2 only. A stepped clock and two synthetic, controllable camera feeds."""
from datetime import datetime, timedelta
from threading import Event
import numpy as np
import cv2
import customtkinter as ctk
from ui import OptionMenu


class Classroom:
    modes = ("Both live", "Camera 2 frozen", "Camera 2 offline", "Both offline", "Duplicate feed", "Dim left seats")

    # Two overlapping angles. Numbers on the images are local face numbers.
    angles = ((0, 1, 2, 5, 6, 7), (2, 3, 4, 7, 8, 9))

    def __init__(self):
        self.centers = [(120 + 240*(i%3), 134 + 144*(i//3)) for i in range(6)]
        self.boxes = [(x-48, y-48, x+48, y+48) for x,y in self.centers]
        self.board = self.seating()
        self.seconds = 0
        self.mode = self.pending = self.modes[0]
        self.base = datetime.now().replace(hour=9, minute=0, second=0, microsecond=0)
        self.generation = 0

    def seating(self):
        board = np.full((405, 720, 3), (54, 65, 39), np.uint8)
        cream = (230, 245, 251)
        mint = (176, 218, 164)
        cv2.putText(board, "SIMULATION", (500, 40), 0, .85, mint, 2, cv2.LINE_AA)
        for i, (x, y) in enumerate(self.centers):
            cv2.circle(board, (x, y), 47, (79, 100, 58), -1, cv2.LINE_AA)
            cv2.circle(board, (x, y), 47, mint, 2, cv2.LINE_AA)
            cv2.putText(board, str(i+1), (x-14, y+15), 0, 1.25, cream, 3, cv2.LINE_AA)
            cv2.line(board, (x-68, y+60), (x+68, y+60), (133, 158, 110), 6, cv2.LINE_AA)
        return board

    def now(self):
        return self.base + timedelta(seconds=self.seconds)

    def camera(self, source):
        return PracticeReader(self, source)

    def install(self, tab):
        self.tab = tab
        parent = tab.upload_btn.master
        if getattr(parent, "simulation", False):
            return
        parent.simulation = True
        tab.upload_btn.pack_forget()
        tab.extras.pack_forget()
        tab.extras.configure(command=lambda: None)
        self.advance_button = ctk.CTkButton(parent, text="Next 10 min", height=42, width=126,
                                             command=lambda: self.advance(tab))
        self.advance_button.pack(side="right")
        menu = OptionMenu(parent, values=list(self.modes), command=self.select,
                                 width=170, height=42, dynamic_resizing=False)
        menu.set(self.pending)
        menu.pack(side="right", padx=10)
        self.menu = menu
        tab.plan = "Practice   ·   Two simulated cameras   ·   Advance with Next 10 min"
        tab.session_label.configure(text=tab.plan)
        tab.idle.winfo_children()[1].configure(text="Simulated classroom")
        tab.idle.winfo_children()[2].configure(text="Choose a camera state and start the lecture.")
        original = tab.capture_and_process

        def manual():
            self.mode = self.pending
            self.generation += 1
            original()

        tab.capture_btn.configure(command=manual)

    def select(self, mode):
        self.pending = mode
        self.menu.set(mode)
        if self.tab.camera_active:
            self.tab.update_status(f"Next step · {mode}. Choose Next 10 min or Capture now.", "blue")
        else:
            self.mode = mode

    def advance(self, tab):
        if not tab.camera_active:
            tab.update_status("Start the practice lecture first.", "blue")
            return
        if tab.busy:
            tab.update_status("Wait for the current checkpoint before advancing.", "blue")
            return
        # Advance just beyond the six-second partial-camera grace period.
        self.mode = self.pending
        elapsed = self.seconds - tab.timing.start
        slot = int(elapsed // tab.timing.interval) + 1
        self.seconds = min(tab.timing.end, tab.timing.start + slot*tab.timing.interval + 7)
        if tab.after_id:
            tab.app.after_cancel(tab.after_id)
            tab.after_id = None
        tab.update_camera_feed()


class PracticeReader:
    def __init__(self, room, source):
        self.room, self.source = room, source
        self.stop = Event()
        room.mode = room.pending
        self.frame = self.key = None

    def snapshot(self):
        room = self.room
        if not room.tab.camera_active:
            room.mode = room.pending
        if self.stop.is_set() or room.mode == "Both offline":
            return None
        if self.source == 1:
            if room.mode == "Camera 2 offline":
                return None
            if room.mode == "Camera 2 frozen" and self.frame is not None:
                return self.frame.copy()
        key = room.seconds, room.generation, room.mode
        if key != self.key:
            self.key = key
            self.frame = room.board.copy()
            if room.mode == "Dim left seats":
                self.frame[:, :180] = cv2.convertScaleAbs(self.frame[:, :180], alpha=0.32)
            angle = "LEFT" if self.source == 0 or room.mode == "Duplicate feed" else "RIGHT"
            caption = f"{angle}     {room.now():%H:%M:%S}     SAMPLE {room.generation+1}"
            cv2.putText(self.frame, caption, (46, 386), 0, .86, (176, 218, 200), 2)
        return self.frame
