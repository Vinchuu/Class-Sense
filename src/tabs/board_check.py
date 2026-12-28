"""Day 2 display rehearsal. Only the sample window is captured."""
from datetime import datetime
import ctypes
import json
import os
from tkinter import messagebox

import customtkinter as ctk
from ui import OptionMenu
import win32api
import win32gui
from PIL import ImageGrab

import config
from ui import ACCENT, CAMERA, GOLD, MUTED, SURFACE, font, heading, quiet

SAMPLES = (
    ("Checkpoint time", "Next capture in 09:45", 13),
    ("Student row", "B  /  027     Sample student", 14),
    ("Lecture subject", "Computer Networks", 16),
    ("Board row", "A  /  108     Sample student", 16),
)
RATINGS = ("Untested", "Clear", "Difficult", "Unreadable")


def display_info(window):
    handle = win32gui.GetParent(window.winfo_id()) or window.winfo_id()
    monitor = win32api.MonitorFromWindow(handle, 2)
    x,y,right,bottom = win32api.GetMonitorInfo(monitor)["Monitor"]
    dpi = ctypes.windll.user32.GetDpiForWindow(ctypes.c_void_p(handle))
    return handle, {"resolution":[right-x,bottom-y], "windows_scale_percent":round(dpi*100/96),
                    "widget_scale_percent":round(window._get_window_scaling()*100),
                    "touch_points_reported_by_windows":win32api.GetSystemMetrics(95)}


def field_notes(evidence):
    """Describe manual findings separately from operating system capabilities."""
    info=evidence["display"]
    width,height=info["resolution"]
    lines=["ClassSense board check",evidence["timestamp"],
           f"{width} × {height}   Windows {info['windows_scale_percent']}%   App {info['widget_scale_percent']}%"]
    for side,label in (("desk","Desk"),("last_row","Last row")):
        lines.extend(["",label])
        for name,pair in evidence["ratings"].items():
            value=pair[side]
            mark="!" if value in ("Difficult","Unreadable") else "-" if value=="Untested" else "+"
            lines.append(f"  {mark} {name}   {value}")
        lines.append(f"  Glare   {evidence['glare'][side]}")
    lines.extend(["",f"Input   {evidence['touch']}",
                  f"Targets activated   {len(evidence['targets_activated'])} of 3",
                  "Target clicks alone cannot verify physical touch input.","","Follow-up"])
    if evidence["review"]:
        lines.append("Recheck in full screen or with a larger Windows scale.")
        lines.extend("  "+name for name in evidence["review"])
    if any(value in ("Some","Severe") for value in evidence["glare"].values()):
        lines.append("Adjust blinds or room lighting and repeat the glare check.")
    if evidence["touch"]=="Missed taps":
        lines.append("Check touch calibration and retry the targets.")
    if evidence["touch"] in ("Touch untested","Mouse only"):
        lines.append("Physical touch remains unverified.")
    if "Untested" in evidence["glare"].values() or any("Untested" in pair.values() for pair in evidence["ratings"].values()):
        lines.append("Complete the remaining viewing checks on site.")
    if lines[-1]=="Follow-up":
        lines.append("No issues marked in the recorded observations.")
    return "\n".join(lines)+"\n"


class BoardCheck(ctk.CTkToplevel):
    def __init__(self,app):
        super().__init__(app)
        self.title("ClassSense board check")
        self.geometry("920x560")
        self.minsize(850,530)
        self.transient(app)
        self.grab_set()
        self.bind("<Escape>",lambda _:self.destroy())
        self.ratings = {}
        self.taps = set()
        self.saved = None
        panel = ctk.CTkFrame(self,fg_color=SURFACE,corner_radius=20)
        panel.pack(fill="both",expand=True,padx=12,pady=12)
        top = ctk.CTkFrame(panel,fg_color="transparent")
        top.pack(fill="x",padx=24,pady=(15,2))
        heading(top,"Board check").pack(side="left")
        self.info = ctk.CTkLabel(top,text="",text_color=MUTED,font=font(14,True))
        self.info.pack(side="right")
        ctk.CTkLabel(panel,text="Read each sample from both positions. Leave untested items unchanged.",
                     text_color=MUTED).pack(anchor="w",padx=24)
        grid = ctk.CTkFrame(panel,fg_color="transparent")
        grid.pack(fill="x",padx=20,pady=6)
        grid.columnconfigure(0,weight=1)
        for i,title in enumerate(("Sample controls","Desk","Last row")):
            ctk.CTkLabel(grid,text=title,font=font(14,True)).grid(row=0,column=i,sticky="w",padx=6)
        for row,(label,sample,size) in enumerate(SAMPLES,1):
            ctk.CTkLabel(grid,text=sample,anchor="w",height=40,corner_radius=10,font=font(size,row in (1,3)),
                         fg_color=CAMERA if row==1 else "#F1F3EB",text_color="#E0EDE2" if row==1 else "#1C302A",
                         padx=12).grid(row=row,column=0,padx=5,pady=3,sticky="ew")
            self.ratings[label] = [self.menu(grid,RATINGS,row,col) for col in (1,2)]
        ctk.CTkLabel(grid,text="Glare or reflections",anchor="w").grid(row=5,column=0,padx=8,sticky="ew")
        self.glare = [self.menu(grid,("Untested","None","Some","Severe"),5,col) for col in (1,2)]
        bar = ctk.CTkFrame(panel,fg_color="transparent")
        bar.pack(fill="x",padx=24,pady=(6,2))
        ctk.CTkLabel(bar,text="Tap each target",font=font(14,True)).pack(side="left")
        from ui import keyboard_target
        self.targets = []
        for index in range(1,4):
            target=ctk.CTkButton(bar,text=str(index),height=44,width=64,fg_color=GOLD,text_color=CAMERA,
                                 hover_color="#F2B778",command=lambda i=index:self.tap(i))
            keyboard_target(target).pack(side="left",padx=(10,0))
            self.targets.append(target)
        self.touch = OptionMenu(bar,values=["Touch untested","Touch reliable","Missed taps","Mouse only"],height=42,width=170)
        self.touch.pack(side="right")
        footer = ctk.CTkFrame(panel,fg_color="transparent")
        footer.pack(side="bottom",fill="x",padx=24,pady=(6,14))
        keyboard_target(ctk.CTkButton(footer,text="Save local check",height=42,command=self.save)).pack(side="right")
        quiet(footer,"Close",self.destroy,width=84,height=42).pack(side="right",padx=8)
        self.open_btn=quiet(footer,"Open folder",self.open_folder,width=120,height=42)
        self.status=ctk.CTkLabel(footer,text="Saves this sample window and your ratings locally.",text_color=MUTED,
                                 wraplength=360,justify="left")
        self.status.pack(side="left")
        self.bind("<Configure>",self.refresh_info)
        self.last_display = None

    def menu(self,grid,values,row,col):
        pick=OptionMenu(grid,values=list(values),height=40,width=154,dynamic_resizing=False)
        pick.grid(row=row,column=col,padx=5,pady=3)
        return pick

    def refresh_info(self,event=None):
        if event is not None and event.widget is not self:
            return
        handle,info = display_info(self)
        if info!=self.last_display:
            self.last_display=info
            width,height=info["resolution"]
            self.info.configure(text=f"{width} × {height}    ·    Windows {info['windows_scale_percent']}%    ·    App {info['widget_scale_percent']}%")
        return handle,info

    def tap(self,index):
        self.taps.add(index)
        self.targets[index-1].configure(text="✓",fg_color=ACCENT,text_color="white",hover_color=ACCENT)

    def open_folder(self):
        os.startfile(self.saved)

    def save(self):
        now=datetime.now().astimezone()
        destination=config.DATA_DIR/"board_checks"/now.strftime("%Y%m%d-%H%M%S-%f")
        try:
            handle,info=self.refresh_info()
            self.update_idletasks()
            photo=ImageGrab.grab(window=handle)
            low,high = photo.convert("L").getextrema()
            if low==high:
                raise ValueError("The sample window could not be captured. Bring it to the front and retry.")
            positions=("desk","last_row")
            ratings={name:dict(zip(positions,[p.get() for p in pair])) for name,pair in self.ratings.items()}
            flagged=[f"{name} ({side})" for name,pair in ratings.items() for side,value in pair.items()
                     if value in ("Difficult","Unreadable")]
            evidence=dict(timestamp=now.isoformat(),display=info,ratings=ratings,review=flagged,
                          glare=dict(zip(positions,[p.get() for p in self.glare])),touch=self.touch.get(),
                          targets_activated=sorted(self.taps),image_pixels=photo.size)
            destination.mkdir(parents=True)
            photo.save(destination/"board.png")
            (destination/"summary.txt").write_text(field_notes(evidence),encoding="utf8")
            (destination/"check.json").write_text(json.dumps(evidence,indent=2),encoding="utf8")
        except Exception as exc:
            messagebox.showerror("Could not save board check",str(exc),parent=self)
            return
        self.saved=destination
        self.status.configure(text=f"Saved locally   ·   {len(flagged)} flagged   ·   {sum(v=='Untested' for p in ratings.values() for v in p.values())} unrated")
        self.open_btn.pack(side="right",padx=4)
