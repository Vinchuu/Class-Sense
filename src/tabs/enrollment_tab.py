"""Collect five consistent face samples before committing an enrollment."""
from concurrent.futures import ThreadPoolExecutor
from tkinter import filedialog, messagebox

import cv2
import customtkinter as ctk
from ui import OptionMenu
from core.performance import LIGHT
from core.roster import register_query, matches_register
import numpy as np
from PIL import Image
from io import BytesIO
from ui import keyboard_target, heading, font, quiet, INK, MUTED, ACCENT, LINE

from core.registry import DuplicateFace, Student, validate_sample, register_template
from tabs.register_review import RegisterReview
from core.attendance import Policy
from core.cameras import Camera, parse_sources
from config import CAMERA_INDEX


class EnrollmentTab:
    poses = ("Look straight ahead", "Turn slightly left", "Turn slightly right",
             "Tilt your chin up a little", "Look ahead naturally")

    def __init__(self, app):
        self.app = app
        app.bind("<Control-f>", self.find_pending, add="+")
        # A real placeholder releases the previous Tk image on every stop/start.
        self.blank_image = ctk.CTkImage(Image.new("RGB", (1, 1), "#162C27"), size=(1, 1))
        self.selected_label = "Individual registration"
        self.selected_id = None
        self.queue_ids = ()
        self.camera_active = False
        self.frame_used = False
        self.reader = None
        self.guidance_timer = None
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.generation = 0
        self.timer = None
        self.pending = None
        self.samples = []
        self.quality = []
        self.crops = []
        self.comparison = None
        self.guided = False

    def render(self, container):
        for _ in self.build_sections(container):
            pass

    def build_sections(self, container):
        self.generation += 1
        self.samples.clear()
        self.quality.clear()
        self.crops.clear()
        self.comparison = None
        self.guided = False
        self.pending = None
        self.frame = None
        self.selected_label = "Individual registration"
        self.selected_id = None
        self.queue_ids = ()
        container.columnconfigure(0, weight=2)
        container.columnconfigure(1, weight=3)
        container.rowconfigure(0, weight=1)
        form = ctk.CTkScrollableFrame(container, fg_color="#FFFEF9")
        form.grid(row=0, column=0, sticky="nsew", padx=(20, 10), pady=20)
        heading(form,"Enrollment").pack(anchor="w",padx=15,pady=(12,15))
        yield
        importer = quiet(form, "Import Excel or CSV", self.import_register, height=44)
        keyboard_target(importer).pack(fill="x", padx=15)
        template = ctk.CTkButton(form, text="Save blank Excel template", command=self.save_template,
                      text_color=ACCENT, fg_color="transparent", hover_color="#E9F0E6",
                      height=44, font=font(13,True))
        keyboard_target(template).pack(anchor="w",padx=15,pady=(3,0))
        yield
        self.search = ctk.CTkEntry(form, placeholder_text="Name, =001 or @A",height=44)
        self.search.pack(fill="x",padx=15,pady=(8,0))
        self.search.bind("<KeyRelease>", self.filter_waiting)
        for action in ("<<Paste>>", "<<Cut>>"):
            self.search.bind(action, lambda event: event.widget.after_idle(self.filter_waiting))
        self.search.bind("<Escape>", self.clear_pending_search)
        self.search.bind("<Down>", lambda event: self.next_pending())
        self.search.bind("<Up>", lambda event: self.next_pending(-1))
        self.register = OptionMenu(form, height=44,dynamic_resizing=False,values=["Individual registration"], command=self.select)
        self.register.pack(fill="x", padx=15, pady=8)
        yield
        self.next_button = quiet(form,"Next pending",self.next_pending,height=44)
        self.next_button.pack(fill="x",padx=15,pady=(0,4))
        self.queue_exit = quiet(form,"End queue",self.end_queue,height=44)
        yield
        self.fields = []
        for label in ("Roll number", "Full name", "Division"):
            ctk.CTkLabel(form, text=label).pack(anchor="w", padx=15)
            entry = ctk.CTkEntry(form, height=35)
            entry.pack(fill="x", padx=15, pady=(0, 6))
            self.fields.append(entry)
        yield
        self.refresh_register()
        yield
        panel = ctk.CTkFrame(container, fg_color="transparent")
        panel.grid(row=0, column=1, sticky="nsew", padx=(10, 20), pady=20)
        preview_area=ctk.CTkFrame(panel,fg_color="#162C27",corner_radius=20)
        preview_area.pack(fill="both",expand=True)
        self.preview = ctk.CTkLabel(preview_area,text="Start the camera or upload five photos",
                                    fg_color="#162C27", text_color="white",font=font(15))
        self.preview.place(relx=.5,rely=.5,anchor="center",relwidth=.96,relheight=.90)
        yield
        self.hint = ctk.CTkLabel(panel,text="",wraplength=375,height=54,font=font(14,True))
        self.hint.pack(fill="x")
        self.compare_btn = quiet(panel,"Review possible duplicate",self.compare,height=44)
        strip=ctk.CTkFrame(panel,fg_color="transparent")
        strip.pack(fill="x",pady=(0,8))
        self.preview_sources = [None]*5
        self.slots=[]
        self.ratings=[]
        for i in range(5):
            yield
            strip.columnconfigure(i,weight=1,uniform="photos")
            slot=ctk.CTkLabel(strip,text=str(i+1),height=57,fg_color="#E9F0E6",text_color=MUTED,
                              font=font(16,True),corner_radius=13)
            slot.grid(row=0,column=i,padx=3,sticky="ew")
            self.slots.append(slot)
            rating = ctk.CTkLabel(strip,text="",height=21,font=font(12,True),text_color=ACCENT)
            rating.grid(row=1,column=i,pady=(1,0))
            self.ratings.append(rating)
            for target in (slot,rating):
                target.bind("<Button-1>",lambda event,index=i:self.explain_photo(index))
        self.controls = []
        for actions in ((("Camera", self.toggle_camera), ("Guided capture", self.guide)),
                        (("Take photo", self.capture), ("Upload photos", self.upload)),
                        (("Reset", self.reset), ("Save enrollment", self.save))):
            yield
            row = ctk.CTkFrame(panel, fg_color="transparent")
            row.pack(fill="x", pady=4)
            for text, command in actions:
                if text=="Save enrollment":
                    button=ctk.CTkButton(row,text=text,command=command,height=44,
                                         text_color_disabled="#52645B",font=font(14,True))
                else:
                    button=quiet(row,text,command,height=44,width=130)
                button.pack(side="left",expand=True,fill="x",padx=3)
                self.controls.append(button)
            if actions[-1][0]=="Save enrollment":
                self.undo=ctk.CTkButton(row,text="Undo",command=self.undo_last,width=70,height=44,
                                       fg_color="transparent",text_color=ACCENT,hover_color="#E9F0E6")
                self.undo.pack(side="left",before=self.controls[5])
        for button in (*self.controls, self.undo, self.next_button, self.queue_exit, self.compare_btn):
            keyboard_target(button)
        yield
        self.update_progress()

    def find_pending(self, event):
        search = getattr(self, "search", None)
        if (search and search.winfo_exists() and search.winfo_ismapped()
                and not self.app.grab_current() and search.cget("state") == "normal"):
            search.focus_set()
            search.select_range(0, "end")
            return "break"

    def clear_pending_search(self, event):
        if self.search.get() and self.search.cget("state") == "normal":
            self.search.delete(0, "end")
            self.filter_waiting()
            return "break"

    def needs_choice(self):
        return self.selected_id is None and (bool(self.queue_ids) or self.selected_label != "Individual registration")

    def set_choices(self,labels):
        self.matches = list(labels)
        choices = self.matches.copy()
        if not self.queue_ids and not self.search.get().strip():
            choices.insert(0,"Individual registration")
        self.register.configure(values=choices or ["No matches"])

    def start_queue(self,keys):
        self.queue_ids = tuple(dict.fromkeys(keys))
        self.queue_exit.pack(after=self.next_button,fill="x",padx=15,pady=(0,4))
        self.refresh_register()
        self.next_pending()

    def end_queue(self):
        if self.queue_ids and self.confirm_discard():
            self.queue_ids = ()
            self.queue_exit.pack_forget()
            self.stop_enrollment_camera()
            self.reset()
            self.select("Individual registration")
            self.refresh_register()

    def refresh_register(self):
        self.search.configure(state="normal")
        if self.search.get():
            self.search.delete(0, "end")
        engine = self.app.face_recognition
        students = engine.registry.students()
        self.waiting = {students[key].label: students[key] for key in self.queue_ids or students
                        if key in students and key not in engine.db.data}
        if self.queue_ids:
            self.queue_exit.configure(text=f"End queue   ·   {len(self.waiting)} of {len(self.queue_ids)} left")
        self.last_query = register_query("")
        self.set_choices(self.waiting)
        self.register.set("Choose a student" if self.queue_ids else "Individual registration")
        self.lock_search()

    def next_pending(self, direction=1):
        if self.samples or self.pending or self.guided:
            return "break"
        self.filter_waiting()
        labels = self.matches
        if labels:
            current = self.register.get()
            index = (labels.index(current) + direction) % len(labels) if current in labels else (0 if direction > 0 else -1)
            self.select(labels[index])
        return "break"

    def filter_waiting(self, event=None):
        if self.samples or self.pending or self.guided:
            return
        query = register_query(self.search.get())
        if query == self.last_query:
            return
        self.last_query = query
        matches = [label for label, student in self.waiting.items()
                   if matches_register(label.casefold(), student.roll, query, student.division)]
        self.set_choices(matches)
        if not any(query):
            label = "Choose a student" if self.queue_ids else "Individual registration"
        elif len(matches) == 1:
            label = matches[0]
        else:
            label = f"{len(matches)} matches · choose a student" if matches else "No matches"
        self.select(label)

    def select(self, label):
        if label == self.selected_label and (self.samples or self.pending):
            self.register.set(label)
            return
        if not self.confirm_discard():
            self.register.set(self.selected_label)
            return
        if self.camera_active and self.selected_label!=label:
            self.stop_enrollment_camera()
        self.register.set(label)
        self.selected_label = label
        student = self.waiting.get(label)
        self.selected_id = student.student_id if student else None
        self.reset()
        for entry in self.fields:
            entry.configure(state="normal")
            entry.delete(0, "end")
        if self.needs_choice():
            for entry in self.fields:
                entry.configure(state="disabled")
        if student:
            for entry, value in zip(self.fields, (student.roll, student.name, student.division)):
                entry.insert(0, value)
                entry.configure(state="disabled",text_color=INK)

    def save_template(self):
        path = filedialog.asksaveasfilename(initialfile="Class register.xlsx", defaultextension=".xlsx",
                                            filetypes=[("Excel workbook","*.xlsx")])
        if path:
            try:
                register_template(path)
                messagebox.showinfo("Register", "Fill in Roll, Name and Division. Then import the saved file.")
            except OSError as exc:
                messagebox.showerror("Cannot save template", str(exc))

    def import_register(self):
        if self.queue_ids:
            messagebox.showinfo("Enrollment queue","End the queue before importing a register.")
            return
        path = filedialog.askopenfilename(filetypes=[("Register", "*.xlsx *.csv")])
        if not path:
            return
        try:
            return RegisterReview(self.app, path, self.imported)
        except Exception as exc:
            messagebox.showerror("Cannot read register", str(exc))

    def imported(self, count):
        current = self.selected_label
        self.refresh_register()
        if current in self.waiting:
            self.register.set(current)
        elif self.needs_choice():
            self.select("Individual registration")
        messagebox.showinfo("Register", f"{count} new records. Select a student to collect five photos.")

    def confirm_discard(self):
        if not self.samples and not self.pending:
            return True
        return messagebox.askyesno("Unsaved enrollment",
            "Discard the current photos and leave this enrollment?", default="no", parent=self.app)

    def lock_search(self):
        locked = bool(self.samples or self.pending or self.guided)
        self.search.configure(state="disabled" if locked else "normal")
        self.next_button.configure(text=f"Next pending   ·   {len(self.matches)}",
                                   state="disabled" if locked or not self.matches else "normal")

    def toggle_camera(self):
        if self.camera_active:
            self.stop_enrollment_camera()
            return
        try:
            sources = parse_sources(self.app.settings_manager.get("sources") or str(CAMERA_INDEX))
        except ValueError as exc:
            self.hint.configure(text=str(exc))
            return
        # Use a local USB camera even when lecture sources are network streams.
        index = next((source for source in sources if isinstance(source, int)), CAMERA_INDEX)
        self.reader = Camera(index)
        self.camera_active = True
        self.controls[0].configure(text="Stop camera")
        self.preview.configure(image=self.blank_image, text=f"Connecting to USB camera {index}...")
        self.preview_frame()

    def cancel_guidance(self):
        if self.guidance_timer is not None:
            self.app.after_cancel(self.guidance_timer)
            self.guidance_timer = None

    def stop_enrollment_camera(self):
        if self.timer is not None:
            self.app.after_cancel(self.timer)
            self.timer = None
        self.cancel_guidance()
        if self.reader is not None:
            self.reader.close() if hasattr(self.reader, "close") else self.reader.stop.set()
            self.reader = None
        self.camera_active = False
        self.frame = None
        self.guided = False
        self.lock_search()
        self.controls[0].configure(text="Camera")
        self.controls[1].configure(text="Guided capture")
        self.preview.configure(image=self.blank_image, text="Camera stopped")

    def leave(self):
        self.stop_enrollment_camera()
        had_queue = bool(self.queue_ids)
        self.queue_ids = ()
        self.queue_exit.pack_forget()
        self.pending = None
        self.samples.clear()
        self.select("Individual registration")
        if had_queue:
            self.refresh_register()
        else:
            self.search.delete(0,"end")
            self.last_query = register_query("")
            self.set_choices(self.waiting)
            self.lock_search()

    def show_frame(self, frame):
        w = max(100, self.preview.winfo_width() - 12)
        h = max(100, self.preview.winfo_height() - 12)
        height, width = frame.shape[:2]
        ratio = min(w / width, h / height, 1)
        scaled = cv2.resize(frame, (max(1, int(width*ratio)), max(1, int(height*ratio))))
        picture = Image.fromarray(cv2.cvtColor(scaled, cv2.COLOR_BGR2RGB))
        scale = self.preview._get_widget_scaling()
        self.preview.configure(image=ctk.CTkImage(picture, size=tuple(max(1,int(v/scale)) for v in picture.size)),text="")

    def preview_frame(self):
        self.timer = None
        if not self.camera_active:
            return
        frame = self.reader.snapshot()
        if frame is not self.frame:
            self.frame_used = False
            if frame is not None:
                self.show_frame(frame)
            else:
                self.preview.configure(image=self.blank_image, text="Camera disconnected. Reconnecting...")
            self.frame = frame
        elif frame is None and self.preview.cget("text").startswith("Connecting"):
            self.preview.configure(text="Waiting for USB camera. Check the device or upload photos.")
        self.timer = self.app.after(155 if LIGHT else 90, self.preview_frame)

    def guide(self):
        self.filter_waiting()
        if self.needs_choice():
            return
        if not self.camera_active:
            self.toggle_camera()
        self.guided = self.camera_active and not self.guided
        self.lock_search()
        self.controls[1].configure(text="Pause guidance" if self.guided else "Guided capture")
        self.cancel_guidance()
        if self.guided:
            self.schedule_guided()

    def schedule_guided(self, accepted=False):
        self.cancel_guidance()
        generation = self.generation

        def take():
            self.guidance_timer = None
            if self.guided and self.generation == generation and self.pending is None:
                self.capture()
        self.guidance_timer = self.app.after(1350 if accepted else 2000, take)

    def capture(self):
        self.filter_waiting()
        if self.needs_choice():
            return
        if self.frame is None:
            self.hint.configure(text="Start the camera and wait for a clear frame.")
            if self.guided:
                self.schedule_guided()
            return
        if self.pending or len(self.samples)>=5:
            return
        if self.frame_used:
            self.hint.configure(text="Waiting for a new camera frame. Check the connection if the image stays still.")
            if self.guided:
                self.schedule_guided()
            return
        self.frame_used = True
        self.validate([self.frame])

    def upload(self):
        self.filter_waiting()
        if self.needs_choice():
            return
        paths = filedialog.askopenfilenames(filetypes=[("Photographs", "*.jpg *.jpeg *.png *.bmp")])
        if paths:
            self.stop_enrollment_camera()
            self.validate(list(paths[:5-len(self.samples)]))

    def validate(self, inputs):
        self.filter_waiting()
        if self.needs_choice() or not inputs or self.pending or len(self.samples) >= 5:
            return
        engine = self.app.face_recognition
        policy = Policy(**(self.app.settings_manager.get("recognition_policy") or {}))
        previous_count = len(self.samples)
        samples = list(self.samples)
        ratings = list(self.quality)
        crops = list(self.crops)
        self.clear_comparison()
        generation = self.generation
        self.hint.configure(text="Checking face count, clarity and identity...")
        self.controls[5].configure(state="disabled")
        self.undo.configure(state="disabled")

        def check():
            accepted = None
            failures = []
            comparison = None
            for index,source in enumerate(inputs,1):
                if generation != self.generation:
                    return None
                try:
                    from core.inputs import load_image
                    frame = load_image(source) if isinstance(source,str) else source
                    raw,quality,crop = engine.enrollment_vector(frame,with_quality=True,with_crop=True)
                    vector = validate_sample(raw,[v for _,v in samples],engine.db,policy)
                    ok,image = cv2.imencode(".jpg",frame)
                    if not ok:
                        raise ValueError("Could not encode the photo.")
                    thumbnail = cv2.resize(crop,None,fx=128/max(crop.shape[:2]),fy=128/max(crop.shape[:2]),interpolation=cv2.INTER_AREA)
                    ok,preview = cv2.imencode(".jpg",thumbnail)
                    if not ok:
                        raise ValueError("Could not prepare the preview.")
                    samples.append((image.tobytes(),vector))
                    if len(samples) > 1:
                        similar = np.asarray([v for _, v in samples[:-1]]) @ vector
                        if similar.max() >= .985:
                            quality = (quality[0], f"Close to photo {int(similar.argmax())+1}. Try another angle.")
                    ratings.append(quality)
                    crops.append(preview.tobytes())
                    accepted = crop
                except DuplicateFace as exc:
                    failures.append(str(exc))
                    comparison = comparison or (exc.key,crop,raw)
                except (ValueError,OSError,cv2.error) as error:
                    reason = str(error) if isinstance(error,ValueError) else "Cannot read this photo."
                    failures.append(f"Photo {index}  ·  {reason}" if len(inputs)>1 else reason)
            return samples,ratings,accepted,failures,crops,comparison

        future = self.worker.submit(check)
        self.pending = future
        self.lock_search()

        def complete():
            if generation != self.generation or self.pending is not future:
                return
            if not future.done():
                self.app.after(70, complete)
                return
            self.pending = None
            try:
                self.samples, self.quality, frame, failures, self.crops, comparison = future.result()
                if frame is not None and not self.camera_active:
                    self.show_frame(frame)
                self.update_progress()
                if comparison:
                    self.guided = False
                    self.controls[1].configure(text="Guided capture")
                    self.comparison = comparison
                    self.compare_btn.pack(after=self.hint,pady=(0,5))
                    self.lock_search()
                    self.hint.configure(text="Possible duplicate. Review privately before continuing.")
                elif failures:
                    self.hint.configure(text=f"{len(self.samples)}/5 saved in this form. {failures[0]}")
            except Exception as exc:
                self.update_progress()
                self.hint.configure(text=str(exc))
            if self.guided:
                self.schedule_guided(accepted=len(self.samples)>previous_count)
        complete()

    def update_progress(self):
        count = len(self.samples)
        self.lock_search()
        self.undo.configure(state="normal" if count else "disabled")
        for i,slot in enumerate(self.slots):
            self.ratings[i].configure(text=f"{self.quality[i][0]}/100" if i<count else "")
            source = (self.crops[i] if i<len(self.crops) else self.samples[i][0]) if i<count else None
            if self.preview_sources[i] is source:
                continue
            self.preview_sources[i] = source
            if source is not None:
                with Image.open(BytesIO(source)) as picture:
                    picture.thumbnail((132, 108))
                    scale = min(66 / picture.width, 54 / picture.height, 1)
                    slot.configure(image=ctk.CTkImage(picture.convert("RGB"),size=tuple(max(1,round(n*scale)) for n in picture.size)),text="")
            else:
                slot.configure(image=self.blank_image,text=str(i+1))
        next_step = self.poses[count] if count < 5 else "Ready to save"
        feedback = f"\nPhoto quality   ·   {self.quality[-1][1]}" if count else ""
        if count == 5:
            from core.quality import enrollment_summary
            policy = Policy(**(self.app.settings_manager.get("recognition_policy") or {}))
            feedback = "\n" + enrollment_summary([v for _, v in self.samples], self.quality, policy)
        self.hint.configure(text=f"{count}/5   {next_step}{feedback}")
        self.controls[5].configure(state="normal" if count == 5 else "disabled",
                                   fg_color=ACCENT if count==5 else "#E1E7DC",text_color_disabled=MUTED)
        missing = self.needs_choice()
        for button in self.controls[1:4]:
            button.configure(state="disabled" if count == 5 or missing else "normal")
        if missing:
            self.hint.configure(text="Choose a pending student to collect photos." if self.matches else
                                "No matching students. Clear the search or try another division.")
        if count == 5:
            self.guided = False
            self.controls[1].configure(text="Guided capture")

    def explain_photo(self,index):
        if index < len(self.quality) and not self.pending:
            score,tip = self.quality[index]
            self.hint.configure(text=f"Photo {index+1}   ·   Quality {score}/100   ·   {tip}\n"
                                     "Based on face size, focus, light, visibility and angle.")

    def undo_last(self):
        if not self.samples or self.pending:
            return
        self.samples.pop()
        self.quality.pop()
        if self.crops:
            self.crops.pop()
        self.clear_comparison()
        self.guided = False
        self.cancel_guidance()
        self.controls[1].configure(text="Guided capture")
        self.update_progress()
        if not self.camera_active:
            self.preview.configure(image=self.blank_image,text="Ready for a replacement photo")

    def clear_comparison(self):
        self.comparison = None
        self.compare_btn.pack_forget()

    def compare(self):
        if self.comparison is None:
            return
        key,crop,probe = self.comparison
        engine = self.app.face_recognition
        try:
            reference = engine.registry.reference(key,probe)
            if not reference:
                raise ValueError("No stored photograph for this profile. Check the directory.")
            with Image.open(BytesIO(reference)) as original:
                photos = [Image.fromarray(cv2.cvtColor(crop,cv2.COLOR_BGR2RGB)), original.convert("RGB")]
            for image in photos:
                image.thumbnail((300,270))
        except Exception as exc:
            messagebox.showerror("Comparison unavailable",str(exc))
            return
        window = ctk.CTkToplevel(self.app)
        window.title("Review possible duplicate")
        window.geometry("710x440")
        window.transient(self.app)
        window.grab_set()
        heading(window,"Review possible duplicate").pack(pady=12)
        quiet(window,"Close comparison",window.destroy,height=40).pack(side="bottom",pady=10)
        ctk.CTkLabel(window,text="This photo was rejected. Neither record has been changed.",
                     text_color=MUTED).pack(side="bottom")
        for image,label in zip(photos,["Submitted photo",engine.labels.get(key,"Stored reference")]):
            card = ctk.CTkFrame(window,fg_color="#FFFEF9")
            card.pack(side="left",expand=True,fill="both",padx=10,pady=6)
            ctk.CTkLabel(card,text=label,font=font(14,True),wraplength=300).pack(pady=5)
            ctk.CTkLabel(card,text="",image=ctk.CTkImage(image,size=image.size)).pack(expand=True)

    def reset(self):
        self.clear_comparison()
        self.cancel_guidance()
        self.generation += 1
        self.pending = None
        self.guided = False
        self.controls[1].configure(text="Guided capture")
        self.samples.clear()
        self.quality.clear()
        self.crops.clear()
        self.comparison = None
        if not self.camera_active:
            self.preview.configure(image=self.blank_image,text="Start the camera or upload five photos")
        self.update_progress()

    def save(self):
        if self.needs_choice() or (self.queue_ids and self.selected_id not in self.queue_ids):
            messagebox.showinfo("Enrollment","Choose a pending student or clear the search first.")
            return
        try:
            student = Student.create(*(entry.get() for entry in self.fields))
            engine = self.app.face_recognition
            key = engine.registry.enroll(student, self.samples, expected_id=self.selected_id, ratings=self.quality)
        except Exception as exc:
            messagebox.showerror("Enrollment failed", str(exc))
            return
        try:
            engine.refresh_student(key)
        except Exception:
            try:
                engine.refresh_gallery()
            except Exception:
                self.stop_enrollment_camera()
                self.samples.clear()
                self.quality.clear()
                self.crops.clear()
                self.comparison = None
                self.select("Individual registration")
                messagebox.showwarning("Enrollment saved",
                    "The photos were saved, but recognition could not reload them. Restart before taking attendance.")
                return
        queue_search = self.search.get() if self.queue_ids else ""
        self.stop_enrollment_camera()
        self.samples.clear()
        self.quality.clear()
        self.crops.clear()
        self.comparison = None
        self.select("Individual registration")
        self.refresh_register()
        if self.queue_ids and self.waiting:
            if queue_search.strip():
                self.search.insert(0, queue_search)
                self.filter_waiting()
            if self.matches:
                self.next_pending()
                self.hint.configure(text="Confirm the next name and roll before starting the camera.")
            else:
                self.hint.configure(text="No more matches. Clear the search to continue the queue.")
        elif self.queue_ids:
            self.end_queue()
            messagebox.showinfo("Queue complete","All selected students have been enrolled.")
        else:
            messagebox.showinfo("Enrollment complete", student.label)
