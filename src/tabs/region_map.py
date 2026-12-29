"""A single keyboard stop for each camera's paused framing map."""
from tkinter import Canvas
import customtkinter as ctk
from core.regions import LABELS, comparison, describe, priority, review_regions
from ui import ACCENT, INK, MUTED, RUST, font


class RegionMap(Canvas):
    def __init__(self, parent, regions, *, previous=None):
        self.regions = regions
        self.previous = previous
        self.queue = review_regions(regions, previous)
        first = priority(regions)
        if self.queue and first not in self.queue:
            first = self.queue[0]
        self.selected = LABELS.index(first or "A1")
        self.rectangles = []
        self.dpi_scale = parent._get_widget_scaling()
        super().__init__(parent, width=1, height=round(132*self.dpi_scale), bg="#F1F3EB",
                         takefocus=1, highlightthickness=2, highlightbackground="#F1F3EB",
                         highlightcolor=ACCENT)
        self.pack(fill="x", padx=6, pady=2)
        self.detail = ctk.CTkLabel(parent, text="", justify="left", anchor="w", text_color=INK,
                                   font=font(13), wraplength=190)
        self.detail.pack(fill="x", padx=10, pady=(0,8))
        self.change = ctk.CTkLabel(parent, text="", justify="left", anchor="w", text_color=MUTED,
                                   font=font(13), wraplength=190) if previous is not None else None
        self.bind("<Key-n>", self.next_warning)
        self.bind("<Configure>", self.paint)
        self.bind("<Button-1>", self.select_at)
        for key, step in (("Left", -1), ("Right", 1), ("Up", -4), ("Down", 4)):
            self.bind(f"<{key}>", lambda event, delta=step: self.move(delta))

    def next_warning(self, event=None):
        if self.queue:
            label = LABELS[self.selected]
            index = self.queue.index(label) + 1 if label in self.queue else 0
            self.select(LABELS.index(self.queue[index % len(self.queue)]))
        return "break"

    def select(self, index):
        if self.rectangles:
            self.itemconfigure(self.rectangles[self.selected], outline="")
            self.itemconfigure(self.rectangles[index], outline=INK)
        self.selected = index
        name = LABELS[index]
        self.detail.configure(text=describe(name, self.regions.get(name)))
        if self.change is not None:
            text = comparison(name, self.regions, self.previous)
            self.change.configure(text=text)
            if text:
                self.change.pack(fill="x", padx=10, pady=(0,8))
            else:
                self.change.pack_forget()

    def move(self, delta):
        index = self.selected + delta
        if 0 <= index < 12 and (abs(delta) == 4 or index//4 == self.selected//4):
            self.select(index)
        return "break"

    def select_at(self, event):
        self.focus_set()
        col = max(0, min(3, event.x*4//self.winfo_width()))
        row = max(0, min(2, event.y*3//self.winfo_height()))
        self.select(row*4+col)

    def paint(self, event=None):
        width, height = self.winfo_width()/4, self.winfo_height()/3
        self.delete("all")
        self.rectangles.clear()
        for i, name in enumerate(LABELS):
            data = self.regions.get(name)
            warn = name in self.queue
            text = name + (" !" if warn else "" if data else " –")
            color = "#FFE4B9" if warn else "#E5EAE2" if not data else "#C5EEE0"
            row, col = divmod(i, 4)
            x, y = col*width, row*height
            rect = self.create_rectangle(x+3, y+3, x+width-3, y+height-3, fill=color,
                                  outline=INK if i == self.selected else "", width=2)
            self.rectangles.append(rect)
            self.create_text(x+width/2, y+height/2, text=text, fill=RUST if warn else INK if data else MUTED,
                             font=("Segoe UI", -round(13*self.dpi_scale), "bold"))
        self.select(self.selected)
