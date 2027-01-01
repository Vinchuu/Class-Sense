import gc
import json
import sqlite3
from ui import keyboard_target, font, heading, line, quiet, ACCENT, INK, RUST, MUTED, WASH, CAMERA, HOVER
from core.attendance import Lecture, Policy
from core.roster import RosterSelection, division_summary
from core.frame_history import FrameHistory
from core.capture_schedule import CaptureSchedule
from tabs.subject_picker import SubjectPicker, short_subject
from tabs.lecture_clock import LectureClock, clock_text
from core.preview import PreviewGrid, framing_rows, run_framing
from threading import Event
from tabs.region_map import RegionMap
from core.cameras import Camera, parse_sources, parse_zones, zone_rectangles
from time import monotonic
from weakref import ref
import numpy as np
import cv2
import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from PIL import Image
from tkinter import Canvas, Misc, messagebox, filedialog, ttk
import customtkinter as ctk
from ui import OptionMenu
from core.performance import LIGHT

from config import (
    THEME_COLORS, FONT_FAMILY, DATA_DIR, get_all_subjects
)
from io import BytesIO
from emotion_overlay import ExpressionPanel

logger = logging.getLogger(__name__)

SELECT_SUBJECT_PLACEHOLDER = "Choose a subject"


class LiveCaptureTab:
    def __init__(self, app):
        self.app = app
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="lecture")
        self.last_was_live = False
        self.unsaved = set()
        self.last_submitted = {}
        self.frame_history = None
        # A real placeholder releases the previous Tk image on every stop/start.
        self.blank_image = ctk.CTkImage(Image.new("RGB", (1, 1), CAMERA), size=(1, 1))
        self.lecture = None
        self.busy = False
        self.finishing = False
        self.cameras = []
        self.roster_file = getattr(app.face_recognition.registry,"roster_path", DATA_DIR / "lecture_rosters.json")
        self.camera_active = False
        self.previewing = False
        self.after_id = None
        self.session_start_time = None
        self._subject_reset_timer = None
        self.timing = None

        # UI elements references
        self.cam_container = None
        self.camera_feed_area = None
        self.camera_label = None
        self.start_btn = None
        self.capture_btn = None
        self.status_label = None
        self.feed_container = None
        self.empty_feed_label = None
        self.subject_dropdown = None

    def render(self, container):
        for _ in self.build_sections(container):
            pass

    def build_sections(self, container):
        self.previewing = False
        self.framing_task = None
        self.framing_poll = None
        self.previous_checks = {}
        self.frozen = False
        self.hidden = False
        self.clock = None
        self.preview_grid = PreviewGrid()
        settings = self.app.settings_manager
        duration = int(settings.get("duration") or 60)
        interval = int(settings.get("analysis_interval") or 10)
        self.plan = f"{duration} minutes    /    Every {interval} min    /    {settings.get('mode') or 'Fast'}"
        page = ctk.CTkFrame(container,fg_color="transparent")
        page.pack(fill="both", expand=True, padx=24, pady=(20,18))
        top = ctk.CTkFrame(page,fg_color="transparent")
        top.pack(fill="x",pady=(0,18))
        heading(top,"Live capture").pack(side="left")
        term = getattr(self.app.face_recognition.registry,"term","")
        if term:
            ctk.CTkLabel(top,text=term,text_color=MUTED).pack(side="left",padx=12)
        self.upload_btn = quiet(top,"Use a photo",self.upload_photo_attendance,height=44,width=128)
        self.upload_btn.pack(side="right")
        self.extras = ctk.CTkButton(top,text="Expressions",command=self.toggle_expressions,
                                   fg_color="transparent",text_color=ACCENT,hover_color=WASH,
                                   width=125,height=44,font=font(14,True))
        self.extras.pack(side="right",padx=10)
        yield
        body = ctk.CTkFrame(page,fg_color="transparent")
        body.pack(fill="both",expand=True)
        options = ctk.CTkFrame(body,fg_color="transparent",width=260)
        options.pack(side="right",fill="y",padx=(22,0))
        options.pack_propagate(False)
        ctk.CTkLabel(options,text="Lecture setup",font=font(18,True)).pack(anchor="w")
        ctk.CTkLabel(options,text="Subject",font=font(13),text_color=MUTED).pack(anchor="w",pady=(10,2))
        yield
        self.subject_font = font(15,True)
        self.subject_dropdown = ctk.CTkButton(options, text="", height=46, anchor="w",
            font=self.subject_font, text_color_disabled="white", command=self.choose_subject)
        self.set_subjects(get_all_subjects())
        self.subject_dropdown.pack(fill="x")
        self.roster_btn = quiet(options,"Select lecture roster",self.edit_roster,height=44)
        self.roster_btn.pack(fill="x",pady=(10,16))
        line(options)
        yield
        self.options = options
        self._expressions = None
        self.activity = ctk.CTkFrame(options,fg_color="transparent")
        self.activity.pack(fill="both",expand=True,pady=(14,0))
        self.activity_title = ctk.CTkLabel(self.activity,text="Checkpoints",font=font(17,True))
        self.activity_title.pack(anchor="w")
        yield
        self.feed_container = ctk.CTkScrollableFrame(self.activity,fg_color="transparent")
        self.feed_container.pack(fill="both",expand=True,pady=(6,0))
        self.schedule=(duration,interval)
        self.show_schedule(duration,interval)
        yield
        main = ctk.CTkFrame(body,fg_color="transparent")
        main.pack(side="left",fill="both",expand=True)
        controls = ctk.CTkFrame(main,fg_color="transparent")
        controls.pack(side="bottom",fill="x")
        self.status_label = ctk.CTkLabel(controls,text="",font=font(13),text_color=MUTED,
                                          anchor="w",justify="left",wraplength=405)
        self.status_label.pack(fill="x",pady=(6,0),side="bottom")
        yield
        self.start_btn = ctk.CTkButton(controls,text="Start lecture",height=46,width=155,
                                      font=font(15,True),command=self.start_automated_session)
        self.start_btn.pack(side="left")
        self.capture_btn = quiet(controls,"Capture now",self.capture_and_process,width=124,height=46,state="disabled",
                                 text_color_disabled="#52645B")
        self.capture_btn.pack(side="left",padx=10)
        self.privacy = ctk.CTkButton(controls,text="Hide view",command=self.toggle_privacy,
                                     fg_color="transparent",text_color=ACCENT,hover_color=WASH,
                                     width=96,height=46,font=font(14,True))
        yield
        self.cam_container = ctk.CTkFrame(main,fg_color=CAMERA,corner_radius=20)
        self.cam_container.pack(fill="both",expand=True,pady=(0,15))
        strip = ctk.CTkFrame(self.cam_container,fg_color="transparent",height=42)
        strip.pack(side="bottom",fill="x",padx=12,pady=(5,10))
        self.session_label = ctk.CTkLabel(strip,text=self.plan,font=font(13,True),
                                           text_color="#E0EDE2",wraplength=395)
        self.session_label.pack(fill="x")
        strip.bind("<Configure>", lambda event: self.session_label.configure(
            wraplength=max(120, int(event.width / strip._get_widget_scaling()) - 12)))
        yield
        self.camera_feed_area = ctk.CTkFrame(self.cam_container,fg_color=CAMERA,corner_radius=0)
        self.camera_feed_area.pack(fill="both",expand=True,padx=8,pady=(8,0))
        self.camera_label = ctk.CTkLabel(self.camera_feed_area,text="",text_color="white",font=font(18))
        self.camera_label.place(relx=.5,rely=.5,anchor="center")
        yield
        self.idle = ctk.CTkFrame(self.camera_feed_area,fg_color="transparent")
        self.idle.place(relx=.5,rely=.49,anchor="center")
        ctk.CTkLabel(self.idle,text="\ue714",font=font(36,family="Segoe MDL2 Assets"),text_color="#F6BC79").pack(pady=(0,12))
        ctk.CTkLabel(self.idle,text="Check the camera angle",font=font(21,True),text_color="white").pack()
        ctk.CTkLabel(self.idle,text="Preview without recording attendance.",text_color="#BDCEC4",font=font(14)).pack(pady=(2,15))
        yield
        self.try_btn = ctk.CTkButton(self.idle,text="Preview cameras",command=self.begin_preview,
                                     corner_radius=21,fg_color="white",hover_color=WASH,text_color=INK,height=44,width=164,font=font(14,True))
        self.try_btn.pack()
        self.stop_preview_btn = quiet(controls,"Stop preview",self.stop_preview,width=119,height=46)
        self.check_btn = quiet(controls,"Check framing",self.check_framing,width=125,height=46)
        for button in (self.upload_btn, self.extras, self.subject_dropdown, self.roster_btn,
                       self.try_btn, self.start_btn, self.capture_btn, self.privacy,
                       self.stop_preview_btn, self.check_btn):
            keyboard_target(button)
        self.on_subject_selected(self.app.subject_var.get())

    def set_subjects(self, subjects):
        self.subjects = tuple(subjects)
        if self.app.subject_var.get() not in self.subjects:
            self.app.subject_var.set(SELECT_SUBJECT_PLACEHOLDER)
        self.update_subject_caption()

    def update_subject_caption(self):
        name = short_subject(self.app.subject_var.get(), self.subject_font.measure)
        self.subject_dropdown.configure(text=f"  {name}  ▾")

    def choose_subject(self):
        if self.lecture or self.busy or self.app.grab_current():
            return

        def choose(value):
            self.app.subject_var.set(value)
            self.on_subject_selected(value)
        SubjectPicker(self.app, self.subject_dropdown, self.subjects, self.app.subject_var.get(), choose)

    def show_framing(self,results,balanced,zones,failed=()):
        if not self.activity.winfo_manager():
            self.toggle_expressions()
        self.activity_title.configure(text="Camera check")
        for child in self.feed_container.winfo_children():
            child.destroy()
        previous, self.previous_checks = self.previous_checks, {}
        for index,detail,ok in framing_rows(len(self.cameras),results,balanced,zones,failed):
            row = ctk.CTkFrame(self.feed_container,fg_color="#F1F3EB",corner_radius=12)
            row.pack(fill="x",pady=3)
            ctk.CTkLabel(row,text=f"Camera {index}",font=font(14,True)).pack(anchor="w",padx=10)
            ctk.CTkLabel(row,text=detail,font=font(13),text_color=INK if ok else RUST,
                         wraplength=190,justify="left").pack(anchor="w",padx=10,pady=(0,5))

            result = results.get(index)
            if result and len(result) > 3:
                setup = (index, result[0].shape[:2], balanced, tuple(map(tuple, zones.get(index, []))))
                before = previous.get(setup)
                self.previous_checks[setup] = result[3]
                if result[3] or before:
                    RegionMap(row, result[3], previous=before)
        self.feed_container._parent_canvas.yview_moveto(0)

    def show_schedule(self,duration,interval):
        self.activity_title.configure(text="Checkpoints")
        for child in self.feed_container.winfo_children():
            child.destroy()
        count = len(range(0,duration,interval))
        scale = self.feed_container._get_widget_scaling()
        # One canvas keeps the timeline cheap to construct even for long classes.
        shown = min(count,6)
        height = 39*shown + (30 if count>shown else 0)
        timeline = Canvas(self.feed_container,width=round(190*scale),height=round(height*scale),
                          highlightthickness=0,bg="#FFFEF9")
        timeline.pack(fill="x")
        for i in range(shown):
            y = 19+39*i
            if i+1<shown:
                timeline.create_line(15,y,15,y+39,fill="#CFDED3",width=2*scale)
            timeline.create_oval(9,y-6,21,y+6,fill=ACCENT if not i else "#D6EBDD",
                                 outline=ACCENT,width=scale)
            timeline.create_text(36,y,text="At start" if not i else f"After {i*interval} min",
                                 anchor="w",fill=INK if not i else MUTED,
                                 font=("Segoe UI",-round(14*scale),"bold" if not i else "normal"))
        if count>shown:
            timeline.create_text(36,height-15,anchor="w",fill=MUTED,
                                 text=f"+ {count-shown} more planned",font=("Segoe UI",-round(13*scale)))
        timeline.scale("all",0,0,scale,scale)

    @property
    def expressions(self):
        if self._expressions is None:
            self._expressions = ExpressionPanel(self.options,self)
        return self._expressions

    def reset_expressions(self,disable=False):
        if self._expressions is not None:
            if disable:
                self._expressions.switch.deselect()
            self._expressions.reset()

    def toggle_expressions(self):
        if self.activity.winfo_manager():
            self.activity.pack_forget()
            self.expressions.pack(fill="x",pady=15)
            self.extras.configure(text=self.activity_title.cget("text"))
        else:
            self.expressions.pack_forget()
            self.activity.pack(fill="both",expand=True,pady=(14,0))
            self.extras.configure(text="Expressions")
            self.expressions.switch.deselect()
            self.expressions.toggle()

    def begin_preview(self):
        if self.lecture or self.busy or self.previewing:
            return
        try:
            sources = parse_sources(self.app.settings_manager.get("sources") or "0")
        except ValueError as exc:
            self.update_status(str(exc),"red")
            return
        self.cameras = [Camera(s) for s in sources]
        self.previewing = True
        self.preview_grid.clear()
        self.idle.place_forget()
        self.capture_btn.pack_forget()
        self.stop_preview_btn.pack(side="left",padx=8)
        self.check_btn.pack(side="left")
        self.upload_btn.configure(state="disabled")
        self.update_status("Preview only. No attendance or photos saved.","blue")
        self.update_camera_feed()

    def stop_preview(self, reuse=False):
        if not self.previewing:
            return
        self.previewing = False
        if self.frozen:
            self.activity_title.configure(text="Checkpoints")
            self.extras.configure(text="Expressions" if self.activity.winfo_manager() else "Checkpoints")
            if not reuse:
                self.show_schedule(*self.schedule)
        if self.after_id:
            self.app.after_cancel(self.after_id)
            self.after_id = None
        if not reuse:
            for camera in self.cameras:
                camera.close() if hasattr(camera, "close") else camera.stop.set()
            self.cameras.clear()
        self.preview_grid.clear()
        self.stop_preview_btn.pack_forget()
        self.check_btn.pack_forget()
        self.frozen = False
        self.previous_checks.clear()
        if self.framing_poll is not None:
            self.app.after_cancel(self.framing_poll)
            self.framing_poll = None
        if self.framing_task:
            self.framing_cancel.set()
            self.framing_task.cancel()
            self.framing_task = None
        self.check_btn.configure(text="Check framing",state="normal")
        self.capture_btn.pack(side="left",padx=10)
        self.upload_btn.configure(state="normal")
        self.camera_label.configure(image=self.blank_image,text="")
        self.session_label.configure(text=self.plan)
        self.idle.place(relx=.5,rely=.49,anchor="center")
        self.on_subject_selected(self.app.subject_var.get())

    def check_framing(self):
        if not self.previewing or self.framing_task:
            return
        if self.frozen:
            self.frozen=False
            self.preview_grid.clear()
            self.show_schedule(*self.schedule)
            if not self.activity.winfo_manager():
                self.extras.configure(text="Checkpoints")
            self.check_btn.configure(text="Check framing")
            self.update_status("Preview only. No attendance or photos saved.","blue")
            self.update_camera_feed()
            return
        frames=self.current_frames()
        if not frames:
            self.previous_checks.clear()
            self.update_status("Wait for a camera to connect first.","red")
            return
        settings=self.app.settings_manager
        balanced=settings.get("mode")=="Balanced"
        try:
            zones=parse_zones(settings.get("zones") or "",len(self.cameras))
        except ValueError as exc:
            self.update_status(str(exc),"red")
            return
        self.check_btn.configure(text="Checking...",state="disabled")
        self.check_btn.update_idletasks()
        self.update_status("Checking size, focus and light without identifying anyone.","blue")
        self.framing_cancel = Event()
        task = self.framing_task = self.worker.submit(
            run_framing, self.app.face_recognition, frames, balanced, zones, self.framing_cancel)

        self.poll_framing(task, balanced, zones)

    def poll_framing(self, task, balanced, zones):
        """Avoid a recursive closure retaining the finished task and its full-size frames."""
        if self.framing_task is not task or not self.previewing:
            return
        self.framing_poll = None
        if not task.done():
            self.framing_poll = self.app.after(80, self.poll_framing, task, balanced, zones)
            return
        self.framing_task=None
        self.check_btn.configure(state="normal")
        try:
            result, failed = task.result()
        except Exception:
            self.previous_checks.clear()
            logger.exception("Framing check failed")
            self.update_status("Could not check the preview. Try again.","red")
            return
        if not result:
            self.previous_checks.clear()
            self.update_status("No camera checks completed. Check connections and retry.", "red")
            return
        self.frozen=True
        self.check_btn.configure(text="Resume view")
        if self.after_id:
            self.app.after_cancel(self.after_id)
            self.after_id=None
        self.show_framing(result, balanced, zones, failed)
        self.preview_grid.clear()
        self.draw_preview({i:v[0] for i,v in result.items()}, failed=failed)
        usable=sum(v[1] for v in result.values())
        total=sum(v[2] for v in result.values())
        self.session_label.configure(text=f"Paused preview    /    {usable} of {total} face views usable")
        if failed:
            self.update_status("Check failed on camera " + ", ".join(map(str, sorted(failed))) +
                               ". Other views are available.", "red")
        else:
            self.update_status("Select a region for advice. Press N on the map for the next warning."
                               if total else "No faces detected. Check the angle, lighting and distance.", "blue")

    def toggle_privacy(self):
        if not self.camera_active:
            return
        self.hidden = not self.hidden
        self.privacy.configure(text="Show view" if self.hidden else "Hide view")
        self.preview_grid.clear()
        self.camera_label.configure(image=self.blank_image,text="")
        if self.hidden:
            if self.clock is None:
                self.clock = LectureClock(self.camera_feed_area)
            self.clock.place(x=0,y=0,relwidth=1,relheight=1)
            self.clock.tk.call("raise",self.clock)
        else:
            self.clock.place_forget()
        self.refresh_clock(monotonic(), self.current_frames())

    def record_checkpoint(self, captures, missing):
        row = ctk.CTkFrame(self.feed_container,fg_color="transparent")
        children = self.feed_container.winfo_children()
        row.pack(fill="x",pady=4,**({"before":children[-2]} if len(children)>1 else {}))
        number = captures[0].checkpoint
        ctk.CTkLabel(row,text=f"{number:02}",width=34,fg_color=WASH if not missing else "#FBE7CE",
                     text_color=ACCENT if not missing else RUST,corner_radius=14,font=font(13,True)).pack(side="left")
        ctk.CTkLabel(row,text=captures[0].time,font=font(14,True)).pack(side="left",padx=10)
        ctk.CTkLabel(row,text=f"{len(captures)} view"+("s" if len(captures)!=1 else ""),
                     text_color=MUTED).pack(side="right",padx=5)
        if len(children)>15:
            children[0].destroy()

    def auto_start_camera(self):
        if getattr(self.app, 'current_page', None) == 'live_capture' and not self.camera_active:
             self.start_automated_session()

    def read_rosters(self):
        if not self.roster_file.exists():
            return {}
        records = json.loads(self.roster_file.read_text(encoding="utf8"))
        if not isinstance(records, dict) or any(
                not isinstance(keys, list) or any(not isinstance(key, str) for key in keys)
                or len(set(keys)) != len(keys) for keys in records.values()):
            raise ValueError("Invalid roster file. Restore lecture_rosters.json from a valid copy.")
        return records

    def edit_roster(self):
        subject = self.app.subject_var.get()
        if self.lecture or subject not in get_all_subjects():
            messagebox.showwarning("Roster", "Select a subject before starting a session.")
            return
        try:
            rosters = self.read_rosters()
        except (ValueError, OSError) as exc:
            messagebox.showerror("Roster", str(exc))
            return
        students = self.app.face_recognition.get_all_students()
        if not students:
            messagebox.showwarning("Roster", "Enroll students first.")
            return
        dialog = ctk.CTkToplevel(self.app)
        dialog.title("Lecture roster - " + subject)
        dialog.geometry("640x520")
        dialog.minsize(570,450)
        dialog.transient(self.app)
        dialog.grab_set()
        engine = self.app.face_recognition
        records = engine.registry.students()
        model = RosterSelection(records,students,engine.labels,rosters.get(subject,[]))
        chosen = model.chosen
        original = chosen.copy()
        controls = ctk.CTkFrame(dialog, fg_color="transparent")
        controls.pack(fill="x", padx=12, pady=10)
        search = ctk.CTkEntry(controls, placeholder_text="Name, =001 or @A",height=44)
        search.pack(side="left", fill="x", expand=True, padx=(0, 8))
        division = OptionMenu(controls, values=["All divisions", *model.divisions],height=44,
                                    command=lambda _: refresh())
        division.pack(side="right")
        toolbar = ctk.CTkFrame(dialog, fg_color="transparent")
        toolbar.pack(fill="x", padx=12)
        count = ctk.CTkLabel(toolbar, text="")
        count.pack(side="right")
        only = ctk.CTkCheckBox(toolbar,height=44,text="Selected only",command=lambda:refresh())
        only.pack(side="right",padx=8)
        details = ctk.CTkLabel(dialog,text="",anchor="w",text_color=MUTED,wraplength=530)
        details.pack(fill="x",padx=16,pady=(6,0))
        panel = ctk.CTkFrame(dialog)
        panel.pack(fill="both", expand=True, padx=12, pady=10)
        scale = panel._get_widget_scaling()
        ttk.Style(dialog).configure("Roster.Treeview", rowheight=round(44*scale))
        table = ttk.Treeview(panel, style="Roster.Treeview", columns=("selected", "student"), show="headings",
                             selectmode="browse")
        table.heading("selected", text="Include")
        table.heading("student", text="Division / roll and name")
        table.column("selected", width=round(94*scale), stretch=False, anchor="center")
        table.column("student", width=340)
        scroll = ttk.Scrollbar(panel, command=table.yview)
        table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        table.pack(fill="both", expand=True)

        for key in model.keys:
            table.insert("", "end", iid=key, values=("Yes" if key in chosen else "", model.labels[key]))

        def refresh(event=None):
            group = None if division.get()=="All divisions" else division.get()
            shown = model.visible(search.get(),group,only.get())
            before = table.get_children()
            if before != tuple(shown):
                current = table.focus()
                lost = current not in shown
                if lost:
                    table.focus("")
                    table.selection_set([])
                table.set_children("", *shown)
                if lost and dialog.focus_get() == table:
                    if shown:
                        index = before.index(current) if current in before else 0
                        target = shown[min(index, len(shown)-1)]
                        table.focus(target)
                        table.selection_set(target)
                        table.see(target)
                    else:
                        search.focus_set()
            undo.configure(state="normal" if model.undo_stack else "disabled")
            redo.configure(state="normal" if model.redo_stack else "disabled")
            count.configure(text=f"{len(chosen)} selected")
            replace_button.configure(state="normal" if shown and set(shown) != chosen else "disabled")
            summary = division_summary(records, chosen)
            added, removed = model.changes()
            if added or removed:
                summary = f"{added} added · {removed} removed" + (f"    |    {summary}" if summary else "")
            details.configure(text=model.summary(shown,group) + ("\n" + summary if summary else ""),
                              text_color=RUST if model.unavailable else MUTED)

        def paint(changed):
            for key in changed:
                table.set(key, "selected", "Yes" if key in chosen else "")
            refresh()

        def apply_selection(keys, include):
            updated = chosen.union(keys) if include else chosen.difference(keys)
            paint(model.replace(updated))

        def focus_row(event=None):
            refresh()
            rows = table.get_children()
            if rows:
                key = table.focus() or rows[0]
                table.focus(key)
                table.selection_set(key)
                table.see(key)
                table.focus_set()
            return "break"

        def cycle_division(direction):
            values = division.cget("values")
            division.set(values[(values.index(division.get()) + direction) % len(values)])
            refresh()
            search.focus_set()
            return "break"

        def toggle(event):
            if event.keysym=="space":
                key = table.focus()
            elif table.identify_region(event.x,event.y)=="cell":
                key = table.identify_row(event.y)
            else:
                return
            if key and key in table.get_children():
                apply_selection([key],key not in chosen)
            return "break"

        def replace_visible():
            visible = set(table.get_children())
            if not visible:
                return
            hidden = len(chosen - visible)
            if hidden and not messagebox.askyesno(
                    "Replace roster selection",
                    f"This removes {hidden} from your selection outside the current view. "
                    f"Only the {len(visible)} shown will remain selected. Continue?",
                    default="no", parent=dialog):
                return
            paint(model.replace(visible))

        def find_student(event):
            search.focus_set()
            search.select_range(0, "end")
            return "break"

        def close(event=None):
            dialog.destroy()
            Misc.focus_set(self.roster_btn)

        dialog.protocol("WM_DELETE_WINDOW", close)
        dialog.bind("<Control-f>", find_student)
        dialog.bind("<Escape>", close)
        dialog.bind("<Map>", lambda event: dialog.after_idle(search.focus_set)
                    if event.widget is dialog else None, add="+")
        for widget in (search, table):
            widget.bind("<Alt-Down>", lambda event: cycle_division(1))
            widget.bind("<Alt-Up>", lambda event: cycle_division(-1))
        search.bind("<Down>", focus_row)
        table.bind("<Control-z>", lambda event: paint(model.undo()))
        table.bind("<Control-y>", lambda event: paint(model.undo(redo=True)))
        table.bind("<ButtonRelease-1>", toggle)
        table.bind("<space>", toggle)
        search.bind("<KeyRelease>", refresh)
        for action in ("<<Paste>>","<<Cut>>"):
            search.bind(action,lambda event:search.after_idle(refresh))
        for label, value in (("Add visible", True), ("Clear visible", False)):
            button = quiet(toolbar, label, lambda v=value: apply_selection(table.get_children(), v),
                           width=106, height=44)
            keyboard_target(button).pack(side="left", padx=(0, 8))

        def save():
            selected = model.selected()
            if not selected:
                messagebox.showwarning("Roster", "Select at least one student.", parent=dialog)
                return
            if model.unavailable and not messagebox.askyesno("Review unavailable students",
                    f"{len(model.unavailable)} previously selected students are no longer enrolled. "
                    f"Save this roster without them? {len(selected)} students will remain.",
                    default="no",parent=dialog):
                return
            try:
                if self.read_rosters()!=rosters or engine.registry.students()!=records:
                    messagebox.showwarning("Roster changed","Reopen the roster to review newer changes.",parent=dialog)
                    return
                updated = {**rosters,subject:selected}
                temp = self.roster_file.with_suffix(".tmp")
                temp.write_text(json.dumps(updated, indent=2), encoding="utf8")
                temp.replace(self.roster_file)
                engine.registry.reviewed(subject)
            except (OSError,ValueError,sqlite3.Error) as exc:
                messagebox.showerror("Roster", str(exc), parent=dialog)
                return
            close()
            self.on_subject_selected(subject)

        actions = ctk.CTkFrame(dialog,fg_color="transparent")
        actions.pack(side="bottom",before=panel,fill="x",padx=12,pady=(0,12))
        undo = quiet(actions, "Undo", lambda: paint(model.undo()), width=62, height=44)
        redo = quiet(actions, "Redo", lambda: paint(model.undo(redo=True)), width=62, height=44)
        reset = quiet(actions, "Reset selection", lambda: paint(model.replace(original)), width=118, height=44)
        replace_button = quiet(actions, "Use only visible", replace_visible, width=124, height=44)
        for button in (undo, redo, reset, replace_button):
            keyboard_target(button).pack(side="left", padx=(0, 6))
        confirm = ctk.CTkButton(actions, text="Save roster", width=112, height=44, command=save)
        keyboard_target(confirm).pack(side="right")
        refresh()

    def new_lecture(self):
        subject = self.app.subject_var.get()
        try:
            roster = self.read_rosters().get(subject, [])
            if self.app.face_recognition.registry.needs_review(subject):
                raise ValueError("The register changed. Review and save this lecture roster again.")
            if not roster or not set(roster).issubset(self.app.face_recognition.get_all_students()):
                raise ValueError("Select a current lecture roster before processing attendance.")
            policy = Policy(**(self.app.settings_manager.get("recognition_policy") or {}))
            settings = self.app.settings_manager
            sources = parse_sources(settings.get("sources") or "0")
            zones = parse_zones(settings.get("zones") or "", len(sources))
            return Lecture(subject, tuple(roster), policy, datetime.now().strftime("%H:%M:%S"),
                           labels={k: self.app.face_recognition.labels[k] for k in roster
                                   if k in self.app.face_recognition.labels},term=self.app.face_recognition.registry.term,
                           balanced=settings.get("mode") == "Balanced", zones=zones,
                           photo_consensus=bool(settings.get("photo_consensus")),
                           roster_check=bool(settings.get("roster_check")),
                           retry_covered=bool(settings.get("retry_covered")),
                           retry_mirror=bool(settings.get("retry_mirror")))
        except (ValueError, OSError, TypeError, sqlite3.Error) as exc:
            messagebox.showwarning("Check lecture settings", str(exc))
            return None

    def start_automated_session(self):
        if self.camera_active:
            self.stop_camera()
            return

        selected_sub = self.app.subject_var.get()
        if not selected_sub or selected_sub == SELECT_SUBJECT_PLACEHOLDER:
            messagebox.showwarning(
                "Select Subject", 
                "Choose a subject under Lecture setup."
            )
            return
            
        if self.lecture or self.busy:
            return
        lecture = self.new_lecture()
        if lecture is None:
            return
        settings = self.app.settings_manager
        sources = parse_sources(settings.get("sources") or "0")
        lecture.live = True
        lecture.strict_timing = bool(settings.get("strict_timing"))
        lecture.guarded_timing = bool(settings.get("guarded_timing")) and not lecture.strict_timing
        lecture.paired_timing = bool(settings.get("paired_timing")) and not (lecture.strict_timing or lecture.guarded_timing)
        self.frame_history = FrameHistory()
        self.lecture = lecture
        self.unsaved.clear()
        self.preview_grid.clear()
        for child in self.feed_container.winfo_children():
            child.destroy()
        self.reset_expressions()
        if self.previewing:
            self.stop_preview(reuse=True)
        else:
            self.cameras = [Camera(source) for source in sources]
        self.idle.place_forget()
        if getattr(self.upload_btn.master, "simulation", False):
            self.upload_btn.pack(side="right", padx=6)
        self.upload_btn.configure(text="Report preview", command=self.preview_report, state="normal")
        self.roster_btn.configure(state="disabled")
        self.privacy.pack(side="right")
        self.hidden = False
        self.camera_active = self.app.camera_active = True
        self.session_start_time = monotonic()
        interval = 60 * int(settings.get("analysis_interval") or 10)
        duration = int(settings.get("duration") or 60)
        self.duration = duration
        self.timing = CaptureSchedule(self.session_start_time, duration*60, interval,
                                      followups=bool(settings.get("followups")),
                                      coverage_checks=bool(settings.get("coverage_checks")))
        self.cancel_reset()
        self._subject_reset_timer = self.app.after(duration * 60000, self.reset_subject_selection)
        self.start_btn.configure(text="End lecture", fg_color=THEME_COLORS["danger"],hover_color="#892D22")
        self.capture_btn.configure(state="normal")
        self.subject_dropdown.configure(state="disabled")
        self.update_status("Connecting cameras...", "blue")
        if settings.get("start_hidden"):
            self.toggle_privacy()
        self.update_camera_feed()

    def preview_report(self):
        from dataclasses import replace
        from core.report_links import select_photos
        from tabs.result_review import ResultReview
        if not self.camera_active or not self.lecture or not self.lecture.captures:
            self.update_status("Wait for the first completed checkpoint.", "blue")
            return
        snapshot = replace(self.lecture, captures=list(self.lecture.captures),
                           missing=dict(self.lecture.missing),
                           stopped_s=int(monotonic() - self.timing.start))
        chosen = select_photos(snapshot)
        status = f"Draft with {len(chosen)} selected photos. Capture continues and the final report may change."
        self.report_preview = ResultReview(self.app, snapshot, snapshot.results(), status, None, positions=chosen)
        return self.report_preview

    def stop_camera(self, send=True):
        if not self.camera_active:
            return
        self.cancel_reset()
        preview = getattr(self, "report_preview", None)
        if preview is not None and preview.winfo_exists():
            preview.destroy()
        self.report_preview = None
        if getattr(self.upload_btn.master, "simulation", False):
            self.upload_btn.pack_forget()
        self.upload_btn.configure(text="Use a photo", command=self.upload_photo_attendance)
        self.lecture.stopped_s = int(monotonic() - self.timing.start)
        self.camera_active = self.app.camera_active = False
        if self.after_id:
            self.app.after_cancel(self.after_id)
            self.after_id = None
        for camera in self.cameras:
            camera.close() if hasattr(camera, "close") else camera.stop.set()
        self.cameras.clear()
        self.last_submitted.clear()
        self.waiting_message = None
        self.frame_history = None
        self.preview_grid.clear()
        self.reset_expressions()
        self.show_schedule(*self.schedule)
        self.privacy.pack_forget()
        self.privacy.configure(text="Hide view")
        if self.clock is not None:
            self.clock.place_forget()
        self.hidden = False
        self.upload_btn.configure(state="normal")
        self.roster_btn.configure(state="normal")
        self.idle.place(relx=.5,rely=.49,anchor="center")
        self.session_label.configure(text=self.plan)
        self.start_btn.configure(text="Start lecture", fg_color=ACCENT,hover_color=HOVER)
        self.capture_btn.configure(state="disabled")
        self.camera_label.configure(image=self.blank_image, text="")
        self.subject_dropdown.configure(state="normal")
        self.finish_lecture(send)

    def current_frames(self):
        frames = {}
        for index, camera in enumerate(self.cameras, 1):
            frame = camera.snapshot()
            if frame is not None:
                frames[index] = frame
        return frames

    def fresh_views(self, frames):
        return {index: frame for index, frame in frames.items()
                if index not in self.last_submitted or self.last_submitted[index]() is not frame}

    def offline_note(self, frames):
        if not frames or len(frames) == len(self.cameras):
            return ""
        missing = [str(i) for i in range(1, len(self.cameras)+1) if i not in frames]
        return "   ·   Offline " + ", ".join(missing)

    def refresh_clock(self, now, frames):
        connected = len(frames)
        if getattr(self, "waiting_message", None) and frames and self.fresh_views(frames):
            if self.status_label.cget("text") == self.waiting_message:
                self.update_status("Video available again. The capture schedule is unchanged.", "blue")
            self.waiting_message = None
        stamp,detail = clock_text(self.duration,now-self.session_start_time,(self.timing.extra_due or self.timing.due)-now,self.busy)
        if self.hidden:
            self.clock.display(stamp,detail,connected,len(self.cameras))
            if not connected:
                summary = "View hidden   ·   No cameras online   ·   Waiting for video"
            elif connected < len(self.cameras):
                summary = f"View hidden   ·   {connected}/{len(self.cameras)} online   ·   Partial coverage"
            else:
                summary = "View hidden   ·   Lecture running   ·   All cameras online"
        else:
            summary = f"Live   ·   {stamp} left    |    {connected}/{len(self.cameras)} cameras    |    {detail}"
        summary += self.offline_note(frames)
        if summary != self.session_label.cget("text"):
            self.session_label.configure(text=summary)

    def update_camera_feed(self):
        if self.frozen or (not self.camera_active and not self.previewing):
            return
        frames = self.current_frames()
        if self.previewing:
            summary = f"Preview only   ·   No attendance   ·   {len(frames)}/{len(self.cameras)} cameras online"
            summary += self.offline_note(frames)
            if self.session_label.cget("text")!=summary:
                self.session_label.configure(text=summary)
            self.draw_preview(frames)
            return
        now = monotonic()
        self.refresh_clock(now, frames)
        if now >= self.timing.end:
            self.cancel_reset()
            self.reset_subject_selection()
            return
        if not self.busy and now >= self.timing.due:
            fresh = self.fresh_views(frames)
            if fresh and (len(fresh) == len(self.cameras) or now - self.timing.due >= 6):
                self.submit_frames(fresh, self.timing.record_attempt(now))
            elif not fresh and now - self.timing.due > 6:
                self.wait_for_video("Waiting for a fresh camera frame. Check connections.")
        elif not self.busy and self.timing.extra_due is not None and now >= self.timing.extra_due:
            extra = self.timing.extra_attempt(now, self.fresh_views(frames))
            if extra:
                self.submit_frames(*extra)
        if not self.busy and self._expressions is not None:
            self._expressions.update_live(frames)
        if self.hidden:
            self.after_id = self.app.after(200,self.update_camera_feed)
            return
        self.draw_preview(frames)

    def draw_preview(self,frames, *, failed=()):
        viewport = self.camera_feed_area.winfo_width(), self.camera_feed_area.winfo_height()
        if self.preview_grid.update(len(self.cameras),frames,viewport,failed):
            if self.preview_grid.canvas is None:
                self.camera_label.configure(image=self.blank_image, text="Waiting for cameras")
            else:
                self._display_image_safe(self.preview_grid.canvas)
        if not self.frozen:
            self.after_id = self.app.after(200 if LIGHT else 120, self.update_camera_feed)

    def wait_for_video(self, message):
        self.waiting_message = message
        self.update_status(message, "red")

    def capture_and_process(self):
        if not self.camera_active or self.busy:
            return
        available = self.current_frames()
        if not available:
            self.wait_for_video("No cameras online. Capture skipped. Check connections.")
            return
        frames = self.fresh_views(available)
        if not frames:
            self.wait_for_video("Waiting for a fresh frame. Try again in a moment.")
            return
        now = monotonic()
        if now >= self.timing.end:
            return
        self.submit_frames(frames, self.timing.record_attempt(now, manual=True))

    def submit_frames(self, frames, timing=None):
        self.busy = True
        lecture = self.lecture
        checkpoint = len(lecture.checkpoints()) + 1
        camera_count = len(self.cameras) or 1
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.update_status("Checking capture against lecture roster...", "blue")
        health = {i: reader.health() for i, reader in enumerate(self.cameras,1) if hasattr(reader,"health")}
        save_draft = self.last_was_live = self.camera_active
        history = self.frame_history if save_draft else None
        if save_draft:
            self.last_submitted.update({index: ref(frame) for index, frame in frames.items()})

        def process():
            captures = []
            repeated = []
            duplicate_feeds = []
            image = None
            for number, frame in frames.items():
                try:
                    if history is not None:
                        zones = zone_rectangles(frame.shape, lecture.zones.get(number, [])) if lecture.balanced else ()
                        key, prior = history.inspect(number, frame, checkpoint, zones)
                        if prior is not None:
                            repeated.append(number)
                            if prior[0] != number:
                                duplicate_feeds.append(f"Camera {number} repeated camera {prior[0]} at checkpoint {prior[1]}")
                            continue
                    capture, image = self.app.face_recognition.observe(
                        frame, lecture, timestamp, number, checkpoint)
                    capture.metrics.update(health.get(number, {}))
                    if timing:
                        capture.metrics.update(timing)
                    captures.append(capture)
                    if history is not None:
                        history.recorded(key)
                        try:
                            similar = history.compare_scene(number, checkpoint, frame)
                            if similar is not None:
                                capture.metrics["similar_point"] = similar
                                capture.metrics.setdefault("warnings", []).append(
                                    f"Very little change since checkpoint {similar}. Check the feed.")
                        except Exception:
                            logger.exception("Optional scene comparison unavailable")
                except Exception:
                    logger.exception("Capture failed for camera %d", number)
            successful = {capture.camera for capture in captures}
            expected = set(frames) if timing and timing.get("followup") in ("Camera recovery", "Coverage retry") else set(range(1, camera_count+1))
            missing = sorted(expected - successful)
            saved = True
            if repeated and captures:
                captures[0].metrics["repeated_cameras"] = repeated
                if duplicate_feeds:
                    captures[0].metrics["duplicate_feeds"] = duplicate_feeds
            if captures and save_draft:
                lecture.reconcile_cameras(captures)
                try:
                    self.app.history.checkpoint(lecture, captures, missing, release_images=True)
                except Exception:
                    logger.exception("Recovery checkpoint failed")
                    saved = False
            return captures, None if save_draft else image, missing, saved, repeated, duplicate_feeds

        def complete(*args):
            self.capture_complete(*args, scheduled=timing is not None and timing["scheduled_s"] is not None)

        self.run_job(process, complete, lambda error: complete([], None, [], False, []))

    def run_job(self, task, complete, failed):
        # All Tk operations stay on the event loop, including scheduling.
        future = self.worker.submit(task)

        def poll():
            if not future.done():
                self.app.after(75, poll)
                return
            try:
                result = future.result()
            except Exception as exc:
                logger.exception("Lecture processing failed")
                failed(str(exc))
            else:
                complete(*result)
        poll()

    def capture_complete(self, captures, image, missing, saved, repeated, duplicate_feeds=(), *, scheduled):
        self.busy = False
        if not captures:
            if repeated:
                detail = duplicate_feeds[0] if duplicate_feeds else "Check the feed"
                self.update_status(f"No new evidence. Repeated images from cameras {repeated}. {detail}.", "red")
            else:
                self.update_status("Recognition failed. Check the image or retry.", "red")
            if scheduled and self.camera_active:
                self.timing.retry(monotonic())
        else:
            self.lecture.append_checkpoint(captures)
            checkpoint = captures[0].checkpoint
            if missing:
                self.lecture.missing[checkpoint] = ", ".join(map(str, missing))
            results, counts = self.lecture.assess()
            if self.camera_active and scheduled:
                self.timing.plan_followup(captures, results, counts, missing)
            self.app.last_attendance = results
            if not saved:
                self.unsaved.add(checkpoint)
            flagged = sum(face.flagged for view in captures for face in view.detections)
            issues = [f"Cam {v.camera} " + ", ".join(v.metrics["warnings"]) for v in captures
                      if v.metrics.get("warnings")]
            if repeated:
                issues.insert(0, duplicate_feeds[0] if duplicate_feeds else f"Repeated images skipped for cameras {repeated}")
            if flagged:
                issues.insert(0, f"Check {flagged} photo flags in report")
            if any(v.metrics.get("screening")=="Unavailable" for v in captures):
                issues.append("Photo screening unavailable")
            if self.unsaved:
                self.update_status(f"Recovery incomplete for {sorted(self.unsaved)}. Finish to save the report.", "red")
            else:
                point_label = "checkpoint" if checkpoint == 1 else "checkpoints"
                view_label = "camera" if len(captures) == 1 else "cameras"
                self.update_status(f"{checkpoint} {point_label} | {len(captures)} {view_label} recorded"
                                   + (f" | Unavailable: {missing}" if missing else "")
                                   + ("\n" + " | ".join(issues) if issues else ""), "#974109" if issues else "blue")
            if self.camera_active:
                self.record_checkpoint(captures,missing)
            elif not self.finishing:
                self.display_image(image)
        if not self.camera_active and not self.finishing:
            if captures:
                self.finish_lecture()
            else:
                self.lecture = None
                self.idle.place(relx=.5,rely=.49,anchor="center")

    def finish_lecture(self, send=True):
        if not self.finishing:
            self.end_time = datetime.now().strftime("%H:%M:%S")
        self.finishing = True
        if self.busy:
            self.app.after(100, self.finish_lecture, send)
            return
        lecture = self.lecture
        if not lecture or not lecture.captures:
            self.lecture = None
            self.finishing = False
            self.update_status("No usable captures. No report generated.", "red")
            return
        self.busy = True
        end = self.end_time
        settings = self.app.settings_manager
        recipient = (settings.get("faculty_emails") or {}).get(lecture.subject)
        email = send and settings.get("email_enabled")
        self.update_status("Preparing lecture report...", "blue")

        def export():
            files = self.app.report_generator.lecture_report(lecture, end)
            status = "Report saved locally."
            if email and not recipient:
                status += " No faculty email configured."
            elif email:
                try:
                    delivered = self.app.email_automation.send_attendance_report(
                        lecture.subject, files, recipient_email=recipient)
                except Exception:
                    logger.exception("Faculty email failed")
                    delivered = False
                status += " Email sent." if delivered else " Email delivery failed."
            return lecture.results(), status, send

        # Release cycles from closed Tk dialogs on the UI thread before the
        # allocation-heavy Word export can trigger font finalizers on its worker.
        def submit_export():
            gc.collect(0)
            self.run_job(export, self.report_complete, lambda error: self.report_failed(error, send))
        self.app.after_idle(submit_export)

    def report_failed(self, error, send):
        self.busy = False
        warning = ("Cancel keeps only saved checkpoints on the dashboard. Unsaved views will be lost."
                   if self.last_was_live else "Cancel discards the upload. You can upload it again.")
        if messagebox.askretrycancel("Report failed", error + "\n" + warning):
            self.finish_lecture(send)
        else:
            self.lecture = None
            self.finishing = False
            self.camera_label.configure(image=self.blank_image,text="")
            self.idle.place(relx=.5,rely=.49,anchor="center")
            self.update_status("Report cancelled. Check the dashboard for saved checkpoints.", "red")

    def report_complete(self, results, status, show):
        self.busy = False
        self.finishing = False
        completed = self.lecture
        self.lecture = None
        self.camera_label.configure(image=self.blank_image,text="")
        self.idle.place(relx=.5,rely=.49,anchor="center")
        self.update_status(status, "blue")
        if show:
            self._show_attendance_result_dialog(results, status, completed)

    def on_subject_selected(self, selected_value):
        self.update_subject_caption()
        try:
            selected = self.read_rosters().get(selected_value, [])
            count = len(selected)
            engine = self.app.face_recognition
            stale = bool(selected) and (engine.registry.needs_review(selected_value) or
                                        bool(set(selected) - set(engine.get_all_students())))
            records = engine.registry.students() if selected else {}
            summary = division_summary(records, selected) or "Ready to start."
            if stale:
                summary = "Roster changed. Edit the roster before starting."
            self.roster_btn.configure(text=f"Edit roster   ·   {count} selected" if count else "Select lecture roster")
            if not self.previewing:
                self.update_status("Choose a subject to begin." if selected_value==SELECT_SUBJECT_PLACEHOLDER
                                   else summary if count else "Select the students attending this lecture.","red" if stale else "blue")
        except (OSError, ValueError, sqlite3.Error) as exc:
            self.update_status(str(exc), "red")

    def cancel_reset(self):
        if self._subject_reset_timer:
            self.app.after_cancel(self._subject_reset_timer)
            self._subject_reset_timer = None

    def reset_subject_selection(self):
        self._subject_reset_timer = None
        self.stop_camera()
        self.app.subject_var.set(SELECT_SUBJECT_PLACEHOLDER)
        self.update_subject_caption()
        self.roster_btn.configure(text="Select lecture roster")

    def update_status(self, text, color):
        color = {"blue":MUTED,"green":ACCENT,"red":"#A7372F"}.get(color,color)
        def _update():
            if hasattr(self, 'status_label') and self.status_label and self.status_label.winfo_exists():
                if text != self.status_label.cget("text") or color != self.status_label.cget("text_color"):
                    self.status_label.configure(text=text, text_color=color)
        _update()

    def upload_photo_attendance(self):
        selected_sub = self.app.subject_var.get()
        if not selected_sub or selected_sub == SELECT_SUBJECT_PLACEHOLDER:
            messagebox.showwarning(
                "Select Subject", 
                "Choose a subject before uploading a photo."
            )
            return

        if self.lecture or self.busy or self.previewing:
            messagebox.showinfo("Session active", "Finish the current lecture before uploading.")
            return
        lecture = self.new_lecture()
        if not lecture:
            return
        path = filedialog.askopenfilename(filetypes=[("Images", "*.jpg;*.png;*.jpeg")])
        if path:
            try:
                from core.inputs import load_image
                image = load_image(path)
            except (cv2.error, OSError, ValueError):
                image = None
            if image is None:
                messagebox.showerror("Photo", "Unable to read the selected image.")
                return
            self.idle.place_forget()
            self.lecture = lecture
            self.unsaved.clear()
            self.submit_frames({1: image})
            self.expressions.submit([image])

    def display_image(self, img):
        self._display_image_safe(img)

    def _display_image_safe(self, img):
        if not hasattr(self, 'cam_container') or not self.cam_container or not self.cam_container.winfo_exists():
            return
        scale = self.camera_feed_area._get_widget_scaling()
        cw = self.camera_feed_area.winfo_width()
        ch = self.camera_feed_area.winfo_height()
        if cw < 10 or ch < 10: return
        
        h, w = img.shape[:2]
        ratio = min(cw/w, ch/h)
        new_w, new_h = max(1, int(w * ratio)), max(1, int(h * ratio))
        
        resized = cv2.resize(img, (new_w, new_h))
        img_rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
        img_pil = Image.fromarray(img_rgb)
        ctk_img = ctk.CTkImage(img_pil, size=(max(1,int(new_w/scale)), max(1,int(new_h/scale))))
        if hasattr(self, 'camera_label') and self.camera_label and self.camera_label.winfo_exists():
            self.camera_label.configure(image=ctk_img, text="")

    def review_updates(self, parent, lecture):
        engine = self.app.face_recognition
        items = list(engine.suggestions(lecture))
        if not items:
            messagebox.showinfo("Appearance review", "No eligible new samples.", parent=parent)
            return
        window = ctk.CTkToplevel(parent)
        window.title("Review appearance updates")
        window.transient(parent)
        window.grab_set()
        title = ctk.CTkLabel(window, text="")
        title.pack(pady=12)
        pictures = ctk.CTkFrame(window)
        pictures.pack(padx=15)
        panels = []
        for caption in ("Original", "Recent"):
            panel = ctk.CTkLabel(pictures, text=caption, compound="top")
            panel.pack(side="left", padx=10, pady=10)
            panels.append(panel)

        def dismiss():
            window.destroy()
            if parent.winfo_exists():
                parent.grab_set()

        window.protocol("WM_DELETE_WINDOW", dismiss)
        window.bind("<Escape>", lambda event: dismiss())

        def advance(approve=False):
            if approve:
                name, face, _ = items[-1]
                try:
                    engine.registry.approve(name, face.sample, policy=lecture.policy)
                    engine.refresh_student(name)
                except Exception as exc:
                    messagebox.showerror("Update failed", str(exc), parent=window)
                    return
            items.pop()
            if items:
                display()
            else:
                dismiss()

        def display():
            name, face, capture = items[-1]
            title.configure(text=f"{lecture.label(name)}   |   {capture.time}")
            try:
                reference = engine.registry.reference(name)
                if not reference:
                    raise ValueError("Missing reference photo.")
                with Image.open(BytesIO(reference)) as picture:
                    original = picture.convert("RGB")
                with Image.open(BytesIO(capture.image_bytes())) as picture:
                    recent = picture.crop(face.box)
            except (ValueError, OSError):
                dismiss()
                messagebox.showerror("Appearance review", "Photo unavailable. No update approved.", parent=parent)
                return
            for panel, picture in zip(panels, (original, recent)):
                picture.thumbnail((270, 270))
                panel.configure(image=ctk.CTkImage(picture, size=picture.size))

        ctk.CTkButton(window, text="Skip", command=advance).pack(side="left", padx=12, pady=15)
        ctk.CTkButton(window, text="Approve same person", command=lambda: advance(True)).pack(
            side="right", padx=12, pady=15)
        display()

    def _show_attendance_result_dialog(self, attendance, status, lecture):
        from tabs.result_review import ResultReview
        ResultReview(self.app, lecture, attendance, status, self.review_updates)
