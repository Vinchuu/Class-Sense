"""A display-only clock. No camera pixels, identity data or additional timers."""
from math import ceil
from tkinter import Canvas
from ui import CAMERA, GOLD


def clock_text(duration,elapsed,until_capture,busy):
    left = max(0,ceil(duration*60-elapsed))
    waiting = max(0,ceil(until_capture))
    minutes,seconds = divmod(left,60)
    stamp = f"{minutes:02}:{seconds:02}"
    if minutes>=60:
        stamp = f"{minutes//60}:{minutes%60:02}:{seconds:02}"
    if busy:
        detail = "Processing capture"
    elif not left:
        detail = "Finishing lecture"
    elif until_capture >= duration*60-elapsed:
        detail = "No more scheduled captures"
    elif not waiting:
        detail = "Waiting for a fresh frame"
    else:
        detail = f"Next capture in {waiting//60:02}:{waiting%60:02}"
    return stamp,detail


class LectureClock(Canvas):
    def __init__(self,parent):
        super().__init__(parent,bg=CAMERA,highlightthickness=0,borderwidth=0)
        self.state_key = None
        self.lines = {}
        self.bind("<Configure>",self.paint)

    def display(self,stamp,detail,online,total):
        key = stamp,detail,online,total
        if key!=self.state_key:
            self.state_key = key
            self.paint()

    def paint(self,event=None):
        if not self.state_key:
            return
        stamp,detail,online,total = self.state_key
        w,h = self.winfo_width(),self.winfo_height()
        if min(w,h)<10:
            return
        scale = min(w/430,h/270,2.1)
        connection = f"{online} of {total} cameras connected" if online else "No cameras connected"
        for y,text,size,color in (
            (.14,"LECTURE TIME LEFT",14,"#BDD6CB"),
            (.39,stamp,70 if len(stamp)<=5 else 60,"#FFFEF9"),
            (.65,detail,22,"#FFFEF9"),
            (.85,connection,18,"#ACE2C8" if online==total else GOLD),
        ):
            # A tick changes only the time and detail. Keep the canvas items
            # and their fonts in place across ticks, resizes and reconnects.
            position = (w/2, h*y)
            style = dict(text=text, fill=color,
                         font=("Segoe UI", -max(1, round(size*scale)), "bold"))
            if y not in self.lines:
                item = self.create_text(*position, **style)
            else:
                item, old_position, old_style = self.lines[y]
                if position != old_position:
                    self.coords(item, *position)
                changes = {k: v for k, v in style.items() if v != old_style[k]}
                if changes:
                    self.itemconfigure(item, **changes)
            self.lines[y] = item, position, style
