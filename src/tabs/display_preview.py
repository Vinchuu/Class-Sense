"""Camera-free examples rendered by the live lecture clock."""
import customtkinter as ctk
from tabs.lecture_clock import LectureClock, clock_text
from ui import font, MUTED

# duration, elapsed, time to capture, processing, online, configured
SAMPLES = {
    "Normal": (60, 753, 447, False, 2, 2),
    "Processing": (90, 600, 600, True, 2, 2),
    "One offline": (60, 1200, 0, False, 1, 2),
    "Disconnected": (60, 1201, -1, False, 0, 2),
    "Last interval": (60, 3420, 180, False, 2, 2),
    "Ending": (60, 3600, 0, False, 2, 2),
}


class DisplayPreview(ctk.CTkToplevel):
    def __init__(self, parent):
        super().__init__(parent)
        self.title("ClassSense · Display preview")
        self.transient(parent)
        self.geometry("760x540")
        self.minsize(670, 410)
        self.bind("<Escape>", lambda event: self.destroy())
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=20, pady=(18, 12))
        ctk.CTkLabel(header, text="Lecture clock", font=font(21, True)).pack(side="left")
        self.ratio = ctk.CTkSegmentedButton(header, values=["16:9", "4:3"], height=36,
                                           command=self.resize)
        self.ratio.set("16:9")
        self.ratio.pack(side="right")
        self.mode = ctk.CTkSegmentedButton(self, values=list(SAMPLES), height=38,
                                          command=self.show_sample)
        self.mode.pack(fill="x", padx=20)
        ctk.CTkLabel(self, text="Simulated lecture   /   Preview uses no camera or recording",
                     text_color=MUTED).pack(side="bottom", pady=(0, 8))
        self.stage = ctk.CTkFrame(self, fg_color="#DCE7E0", corner_radius=16)
        self.stage.pack(fill="both", expand=True, padx=20, pady=(16, 8))
        self.clock = LectureClock(self.stage)
        self.stage.bind("<Configure>", self.resize, add="+")
        self.show_sample("Normal")

    def resize(self, event=None):
        ratio = 16/9 if self.ratio.get() == "16:9" else 4/3
        height = max(1, min(self.stage.winfo_height()-24,
                            (self.stage.winfo_width()-24)/ratio))
        self.clock.place(relx=.5, rely=.5, anchor="center",
                         width=round(height*ratio), height=round(height))

    def show_sample(self, name):
        self.mode.set(name)
        duration, elapsed, waiting, busy, online, total = SAMPLES[name]
        self.clock.display(*clock_text(duration, elapsed, waiting, busy), online, total)
