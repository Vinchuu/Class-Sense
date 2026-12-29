"""A single keyboard stop for each camera's paused framing map."""
from tkinter import Canvas
import customtkinter as ctk
from core.regions import LABELS, describe, issues, priority
from ui import ACCENT, INK, MUTED, RUST, font


class RegionMap(Canvas):
    def __init__(self, parent, regions):
        self.regions = regions
        self.selected = LABELS.index(priority(regions) or "A1")
        self.dpi_scale = parent._get_widget_scaling()
        super().__init__(parent, width=1, height=round(132*self.dpi_scale), bg="#F1F3EB",
                         takefocus=1, highlightthickness=2, highlightbackground="#F1F3EB",
                         highlightcolor=ACCENT)
        self.pack(fill="x", padx=6, pady=2)
        self.detail = ctk.CTkLabel(parent, text="", justify="left", anchor="w", text_color=INK,
                                   font=font(13), wraplength=190)
        self.detail.pack(fill="x", padx=10, pady=(0,8))
        self.bind("<Configure>", self.paint)
        self.bind("<Button-1>", self.select_at)
        for key, step in (("Left", -1), ("Right", 1), ("Up", -4), ("Down", 4)):
            self.bind(f"<{key}>", lambda event, delta=step: self.move(delta))

    def move(self, delta):
        index = self.selected + delta
        if 0 <= index < 12 and (abs(delta) == 4 or index//4 == self.selected//4):
            self.selected = index
            self.paint()
        return "break"

    def select_at(self, event):
        self.focus_set()
        col = max(0, min(3, event.x*4//self.winfo_width()))
        row = max(0, min(2, event.y*3//self.winfo_height()))
        self.selected = row*4+col
        self.paint()

    def paint(self, event=None):
        width, height = self.winfo_width()/4, self.winfo_height()/3
        self.delete("all")
        for i, name in enumerate(LABELS):
            data = self.regions.get(name)
            warn = data and issues(data)
            text = name + (" !" if warn else "" if data else " –")
            color = "#E5EAE2" if not data else "#FFE4B9" if warn else "#C5EEE0"
            row, col = divmod(i, 4)
            x, y = col*width, row*height
            self.create_rectangle(x+3, y+3, x+width-3, y+height-3, fill=color,
                                  outline=INK if i == self.selected else "", width=2)
            self.create_text(x+width/2, y+height/2, text=text, fill=RUST if warn else INK if data else MUTED,
                             font=("Segoe UI", -round(13*self.dpi_scale), "bold"))
        name = LABELS[self.selected]
        self.detail.configure(text=describe(name, self.regions.get(name)))
