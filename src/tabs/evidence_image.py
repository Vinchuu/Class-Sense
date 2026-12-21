"""Fit, zoom and pan one existing evidence image without saving new files."""
from tkinter import Canvas
from PIL import Image, ImageTk
from ui import CAMERA, SURFACE


class EvidenceImage(Canvas):
    def __init__(self, parent):
        super().__init__(parent, bg=CAMERA, bd=0, highlightthickness=0, width=1, height=1)
        self.photo = self.rendered = None
        self.pending = None
        self.item = self.create_image(0, 0, anchor="center")
        self.message = self.create_text(0, 0, fill=SURFACE, font=("Segoe UI", 11), justify="center")
        self.bind("<Configure>", self.schedule)
        self.bind("<Button-1>", self.start_drag)
        self.bind("<B1-Motion>", self.drag)
        self.bind("<MouseWheel>", self.wheel)
        self.bind("<Double-1>", self.toggle)
        self.bind("<Destroy>", self.cancel)

    def cancel(self, event=None):
        if self.pending is not None:
            self.after_cancel(self.pending)
            self.pending = None

    def load(self, photo=None, message=""):
        self.cancel()
        self.itemconfigure(self.item, image="")
        self.itemconfigure(self.message, text=message)
        self.rendered = None
        self.photo = photo
        self.fit()

    def fit(self):
        self.zoom = 1
        self.cx = self.photo.width/2 if self.photo else 0
        self.cy = self.photo.height/2 if self.photo else 0
        self.configure(cursor="")
        self.schedule()

    def scale(self):
        return self.zoom * min(self.winfo_width()/self.photo.width,
                               self.winfo_height()/self.photo.height, 3)

    def magnify(self, factor, x=None, y=None):
        if self.photo is None:
            return
        old = self.scale()
        self.zoom = max(1, min(self.zoom * factor, 16))
        if x is not None:
            change = 1/old - 1/self.scale()
            self.cx += (x-self.winfo_width()/2)*change
            self.cy += (y-self.winfo_height()/2)*change
        self.configure(cursor="fleur" if self.zoom > 1 else "")
        self.schedule()

    def wheel(self, event):
        self.magnify(1.25 if event.delta > 0 else .8, event.x, event.y)

    def toggle(self, event):
        if self.zoom > 1:
            self.fit()
        else:
            self.magnify(3, event.x, event.y)

    def start_drag(self, event):
        self.anchor = event.x, event.y

    def drag(self, event):
        if self.photo is not None and self.zoom > 1:
            x, y = self.anchor
            self.cx -= (event.x-x)/self.scale()
            self.cy -= (event.y-y)/self.scale()
            self.start_drag(event)
            self.schedule()

    def schedule(self, event=None):
        if self.pending is None:
            self.pending = self.after_idle(self.paint)

    def paint(self):
        self.pending = None
        w, h = self.winfo_width(), self.winfo_height()
        self.coords(self.message, w/2, h/2)
        self.itemconfigure(self.message, width=max(1, w-24))
        if self.photo is None or min(w, h) < 2:
            return
        scale = self.scale()
        # Clamp the source rectangle before resizing. Even at 16x zoom
        # the new image is never larger than the visible canvas.
        sw, sh = min(w/scale, self.photo.width), min(h/scale, self.photo.height)
        x = max(0, min(self.cx-sw/2, self.photo.width-sw))
        y = max(0, min(self.cy-sh/2, self.photo.height-sh))
        self.cx, self.cy = x+sw/2, y+sh/2
        size = max(1, round(sw*scale)), max(1, round(sh*scale))
        patch = self.photo.resize(size, Image.Resampling.BILINEAR,
                                  box=(x, y, min(x+sw, self.photo.width), min(y+sh, self.photo.height)))
        self.rendered = ImageTk.PhotoImage(patch, master=self)
        self.coords(self.item, w/2, h/2)
        self.itemconfigure(self.item, image=self.rendered)
