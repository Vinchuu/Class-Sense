import logging
import re
from core.inputs import valid_email, filename_part
from tkinter import TclError, Misc, messagebox, filedialog
from dataclasses import asdict
from core.attendance import Policy, threshold_trial, best_cutoff
import csv
from core.capture_schedule import schedule_minutes, describe_schedule
from core.cameras import parse_sources, parse_zones, plaintext_streams
import customtkinter as ctk
from ui import OptionMenu

import config
from ui import keyboard_target, font, heading, MUTED, quiet, ACCENT, RUST
from tabs.board_check import BoardCheck
from tabs.display_preview import DisplayPreview
from config import (
    THEME_COLORS, FONT_FAMILY, get_all_subjects
)


logger = logging.getLogger(__name__)


class SettingsTab:
    def __init__(self, app):
        self.app = app
        self.body = None
        app.bind("<FocusIn>", self.keep_visible, add="+")
        app.bind("<Control-s>", self.save_shortcut, add="+")
        app.bind("<Alt-Right>", lambda event: self.cycle_section(1), add="+")
        app.bind("<Alt-Left>", lambda event: self.cycle_section(-1), add="+")
        self.email_checkbox = None
        self.analysis_interval = None
        self.attendance_interval = None
        self.email_entry = None
        self.pass_entry = None
        self.current_subjects = {}
        self.fac_entries = {}

    def active(self):
        return (self.app.current_page == "settings" and self.body is not None
                and self.body.winfo_exists() and not self.app.grab_current())

    def keep_visible(self, event):
        if self.app.current_page != "settings" or not getattr(self, "section", None):
            return
        section = self.sections.get(self.section)
        widget = event.widget
        if not section or not str(widget).startswith(str(section) + "."):
            return
        canvas = section._parent_canvas
        top = widget.winfo_rooty() - canvas.winfo_rooty()
        bottom = top + widget.winfo_height()
        height = canvas.winfo_height()
        if top < 4 or bottom > height - 4:
            delta = top - 12 if top < 4 else bottom - height + 12
            canvas.yview_moveto((canvas.canvasy(0) + delta) / max(1, section.winfo_height()))

    def save_shortcut(self, event):
        if self.active():
            self.save_settings()
            return "break"

    def cycle_section(self, direction):
        if self.active():
            names = list(self.builders)
            self.select_section(names[(names.index(self.section)+direction) % len(names)])
            Misc.focus_set(self.save_button)
            return "break"

    def snapshot(self, section):
        if section == "Lecture":
            sources = self.original_sources if self.sources_hidden else self.sources.get("1.0", "end-1c")
            return (self.duration.get(), self.analysis_interval.get(), self.start_hidden.get(),
                    sources, self.mode.get(), self.zones.get("1.0", "end-1c"), self.followups.get(), self.coverage_checks.get())
        if section == "Recognition":
            return (tuple(entry.get() for entry in self.cutoffs.values()), self.confirmation.get(),
                    self.retry_mirror.get(), self.retry_covered.get(), self.photo_consensus.get(),
                    self.roster_check.get())
        if section == "Subjects":
            return (self.new_sub_entry.get(), self.new_email_entry.get(),
                    {name: entry.get() for name, entry in self.fac_entries.items()})
        return self.email_checkbox.get(), self.email_entry.get(), self.pass_entry.get()

    def changes(self):
        return [name for name in self.sections if self.snapshot(name) != self.saved[name]]

    def confirm_leave(self):
        changed = self.changes()
        if not changed:
            return True
        decision = messagebox.askyesnocancel(
            "Unsaved settings",
            f"Save changes in {', '.join(changed)}?\n\nChoose No to discard edits or Cancel to keep editing.",
            default="cancel", parent=self.app)
        if decision is None:
            return False
        return self.save_settings(notify=False) if decision else True

    def render(self, container):
        self.saved = {}
        page=ctk.CTkFrame(container,fg_color="transparent")
        page.pack(fill="both",expand=True,padx=28,pady=24)
        top=ctk.CTkFrame(page,fg_color="transparent")
        top.pack(fill="x",pady=(0,18))
        heading(top,"Settings").pack(side="left")
        self.save_button = keyboard_target(ctk.CTkButton(top, text="Save settings", height=44,
                                                       command=self.save_settings, font=font(14, True)))
        self.save_button.pack(side="right")
        keyboard_target(quiet(top, "Board check", lambda: BoardCheck(self.app), height=44)).pack(
            side="right", padx=10)
        self.sections = {}
        self.builders = {"Lecture":self.lecture_controls, "Recognition":self.recognition_controls,
                         "Subjects":self.subject_controls, "Email":self.email_controls}
        self.section = None
        self.tabs = ctk.CTkSegmentedButton(page,values=list(self.builders),command=self.select_section,
                                           height=44,font=font(14,True))
        self.tabs.pack(fill="x",pady=(0,14))
        self.body = ctk.CTkFrame(page,fg_color="transparent")
        self.body.pack(fill="both",expand=True)
        self.body.rowconfigure(0,weight=1)
        self.body.columnconfigure(0,weight=1)
        self.select_section("Lecture")

    def get_section(self,name):
        if name not in self.sections:
            section = ctk.CTkScrollableFrame(self.body,fg_color="#FFFEF9",corner_radius=16)
            self.builders[name](section)
            self.sections[name] = section
            self.saved[name] = self.snapshot(name)
        return self.sections[name]

    def select_section(self,name):
        if self.section==name:
            return
        section = self.get_section(name)
        section.grid(row=0,column=0,sticky="nsew")
        if self.section is not None:
            self.sections[self.section].grid_forget()
        self.section = name
        self.tabs.set(name)

    def lecture_controls(self,gen_card):
        ctk.CTkLabel(gen_card,text="Capture schedule",font=font(18,True)).pack(anchor="w",padx=20,pady=(15,4))
        fields=ctk.CTkFrame(gen_card,fg_color="transparent")
        fields.pack(fill="x",padx=20,pady=(4,0))
        inputs = []
        def minutes(label,key,default):
            col=ctk.CTkFrame(fields,fg_color="transparent")
            col.pack(side="left",padx=(0,30))
            ctk.CTkLabel(col,text=label,text_color=MUTED).pack(anchor="w")
            value = ctk.StringVar(master=col, value=str(self.app.settings_manager.get(key) or default))
            inputs.append(value)
            entry=ctk.CTkEntry(col,width=185,height=44,textvariable=value)
            entry.pack(anchor="w")
            return entry
        self.duration=minutes("Lecture length (min)","duration",60)
        self.analysis_interval=minutes("Capture every (min)","analysis_interval",10)
        self.schedule_hint = ctk.CTkLabel(gen_card, text="", font=font(13, True))
        self.schedule_hint.pack(anchor="w", padx=20, pady=(4, 10))

        def preview_schedule(*args):
            try:
                slots = schedule_minutes(self.duration.get(), self.analysis_interval.get())
            except ValueError as exc:
                self.schedule_hint.configure(text=str(exc), text_color=RUST)
            else:
                self.schedule_hint.configure(text=describe_schedule(slots), text_color=ACCENT)

        for value in inputs:
            token = value.trace_add("write", preview_schedule)
            fields.bind("<Destroy>", lambda event, v=value, t=token: v.trace_remove("write", t), add="+")
        preview_schedule()
        privacy = ctk.CTkFrame(gen_card, fg_color="transparent")
        privacy.pack(fill="x", padx=20, pady=(0, 16))
        self.start_hidden = ctk.CTkCheckBox(privacy, text="Start lectures with the camera view hidden")
        if self.app.settings_manager.get("start_hidden"):
            self.start_hidden.select()
        self.start_hidden.pack(side="left")
        keyboard_target(quiet(privacy, "Display preview", lambda: DisplayPreview(self.app), height=44)).pack(side="right")
        ctk.CTkLabel(gen_card, text="Lecture cameras | One USB index or stream URL per line").pack(
            anchor="w", padx=20)
        self.sources = ctk.CTkTextbox(gen_card, height=80)
        self.sources.pack(fill="x", padx=20, pady=5)
        self.original_sources = self.app.settings_manager.get("sources") or "0"
        self.sources_hidden = "://" in self.original_sources
        self.sources.insert("1.0", "Stream addresses hidden" if self.sources_hidden else self.original_sources)
        if self.sources_hidden:
            self.sources.configure(state="disabled")
            def reveal():
                self.sources_hidden = False
                self.sources.configure(state="normal")
                self.sources.delete("1.0","end")
                self.sources.insert("1.0",self.original_sources)
                reveal_btn.destroy()
            reveal_btn = ctk.CTkButton(gen_card,text="Show and edit stream addresses",command=reveal,height=44)
            keyboard_target(reveal_btn).pack(anchor="w",padx=20,pady=4)
        ctk.CTkLabel(gen_card, text="Fast uses the whole frame. Balanced also checks overlapping zones.").pack(
            anchor="w", padx=20)
        self.mode = OptionMenu(gen_card, values=["Fast", "Balanced"])
        self.mode.set(self.app.settings_manager.get("mode") or "Fast")
        self.mode.pack(anchor="w", padx=20, pady=8)
        ctk.CTkLabel(gen_card, text="Optional zones | Camera (1-based), left %, top %, width %, height %").pack(
            anchor="w", padx=20)
        ctk.CTkLabel(gen_card, text="One zone per line. Leave blank for automatic tiles. Example  1,0,0,55,55", wraplength=420, justify="left").pack(
            anchor="w", padx=20, pady=(4, 8))
        self.zones = ctk.CTkTextbox(gen_card, height=80)
        self.zones.pack(fill="x", padx=20, pady=(0, 12))
        self.zones.insert("1.0", self.app.settings_manager.get("zones") or "")

        self.followups = ctk.CTkCheckBox(gen_card, text="Allow late arrival and camera recovery checks")
        if self.app.settings_manager.get("followups"):
            self.followups.select()
        self.followups.pack(anchor="w", padx=20, pady=8)
        ctk.CTkLabel(gen_card, text="If the last scheduled capture gives a student their first match and "
                     "they still need review, try once more after 75 seconds if time remains. After partial outages, retry recovered feeds once between scheduled checks.",
                     wraplength=440, justify="left").pack(anchor="w", padx=20)

        self.coverage_checks = ctk.CTkCheckBox(gen_card, text="Retry poor camera coverage (up to twice per lecture)")
        if self.app.settings_manager.get("coverage_checks"):
            self.coverage_checks.select()
        self.coverage_checks.pack(anchor="w", padx=20, pady=8)

    def recognition_controls(self,gen_card):
        ctk.CTkLabel(gen_card, text="Match thresholds",
                     font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=20)
        self.cutoffs = {}
        policy = Policy(**(self.app.settings_manager.get("recognition_policy") or {}))
        for key, value in asdict(policy).items():
            line = ctk.CTkFrame(gen_card, fg_color="transparent")
            line.pack(fill="x", padx=20, pady=3)
            ctk.CTkLabel(line, text=key.title(), anchor="w", width=200).pack(side="left")
            entry = ctk.CTkEntry(line, width=90, height=44)
            entry.insert(0, str(value))
            entry.pack(side="left", padx=10)
            self.cutoffs[key] = entry
        estimate = ctk.CTkButton(gen_card, text="Estimate match threshold from labelled CSV",
                                 command=self.estimate_match, height=44)
        keyboard_target(estimate).pack(anchor="w", padx=20, pady=8)
        ctk.CTkLabel(gen_card, text="Columns: label,score   |   Labels: genuine or impostor",
                     text_color=THEME_COLORS["text_dim"]).pack(anchor="w", padx=20, pady=(0, 12))

        self.retry_mirror = ctk.CTkCheckBox(gen_card, text="Retry mirrored faces and recover detail in Guarded + Balanced (experimental)")
        if self.app.settings_manager.get("retry_mirror"):
            self.retry_mirror.select()
        self.retry_mirror.pack(anchor="w", padx=20, pady=6)
        self.retry_covered = ctk.CTkCheckBox(gen_card, text="Retry borderline matches with the lower face masked (experimental)")
        if self.app.settings_manager.get("retry_covered"):
            self.retry_covered.select()
        self.retry_covered.pack(anchor="w", padx=20, pady=6)
        ctk.CTkLabel(gen_card, text="Live lecture confirmation", font=ctk.CTkFont(weight="bold")).pack(
            anchor="w", padx=20, pady=(8, 4))
        self.photo_consensus = ctk.CTkCheckBox(gen_card, text="Check support across permanent photos (experimental)")
        if self.app.settings_manager.get("photo_consensus"):
            self.photo_consensus.select()
        self.photo_consensus.pack(anchor="w", padx=20, pady=6)
        self.roster_check = ctk.CTkCheckBox(gen_card, text="Check matches against other students in this semester")
        if self.app.settings_manager.get("roster_check"):
            self.roster_check.select()
        self.roster_check.pack(anchor="w", padx=20, pady=4)
        ctk.CTkLabel(gen_card, text="Uses permanent references outside the roster locally. Tied or stronger outside matches go to review. Guarded also holds qualifying outside matches within the margin. "
                     "Only roster students appear in results.", wraplength=465, justify="left").pack(
                         anchor="w", padx=20, pady=4)
        self.confirmation = OptionMenu(gen_card, values=["Standard", "Guarded", "Paired", "Separated"], width=180)
        self.confirmation.set("Separated" if self.app.settings_manager.get("strict_timing") else
                              "Guarded" if self.app.settings_manager.get("guarded_timing") else
                              "Paired" if self.app.settings_manager.get("paired_timing") else "Standard")
        self.confirmation.pack(anchor="w", padx=20)
        ctk.CTkLabel(gen_card, text="Standard accepts one strong match or two qualifying checkpoints. "
                     "Guarded skips flagged faces and requires valid times. It accepts one score at least 0.10 above Strong "
                     "or two matches a minute apart. If Strong exceeds 0.90, only a pair qualifies. "
                     "Paired requires two qualifying checkpoints at least 60 seconds apart. "
                     "Separated also requires one strong match. Single-photo uploads always use Standard.",
                     wraplength=465, justify="left").pack(anchor="w", padx=20, pady=(6,10))

    def email_controls(self,smtp_card):
        ctk.CTkLabel(smtp_card, text="Email delivery", 
                    font=ctk.CTkFont(family=FONT_FAMILY, size=18, weight="bold"),
                    text_color=THEME_COLORS['primary']).pack(anchor="w", padx=20, pady=(20, 10))
        
        self.email_checkbox = ctk.CTkCheckBox(smtp_card, text="Send reports by email after each lecture",
                                             font=ctk.CTkFont(family=FONT_FAMILY),
                                             fg_color=THEME_COLORS['primary'],
                                             hover_color=THEME_COLORS['primary_dark'])
        if self.app.settings_manager.get("email_enabled"):
            self.email_checkbox.select()
        self.email_checkbox.pack(anchor="w", padx=20, pady=10)
        
        ctk.CTkLabel(smtp_card, text="Sender email", anchor="w", 
                    font=ctk.CTkFont(family=FONT_FAMILY, weight="bold"),
                    text_color=THEME_COLORS['text_dim']).pack(fill="x", padx=20, pady=(10, 5))
        self.email_entry = ctk.CTkEntry(smtp_card, height=44, font=ctk.CTkFont(family=FONT_FAMILY),
                                       border_color=THEME_COLORS['primary'])
        self.email_entry.insert(0, self.app.email_automation.sender_email or "")
        self.email_entry.pack(fill="x", padx=20, pady=(0, 15))
        
        ctk.CTkLabel(smtp_card, text="App password", anchor="w", 
                    font=ctk.CTkFont(family=FONT_FAMILY, weight="bold"),
                    text_color=THEME_COLORS['text_dim']).pack(fill="x", padx=20, pady=(0, 5))
        self.pass_entry = ctk.CTkEntry(smtp_card, show="*", height=44, font=ctk.CTkFont(family=FONT_FAMILY),
                                      border_color=THEME_COLORS['primary'])
        self.pass_entry.insert(0, self.app.email_automation.sender_password or "")
        self.pass_entry.pack(fill="x", padx=20, pady=(0, 20))

        from ui import quiet
        test = quiet(smtp_card, "Test connection", lambda: self.test_connection(test), height=42)
        test.pack(anchor="w", padx=20, pady=(0, 16))

    def test_connection(self, button):
        from ui import maintenance_job
        from email_automation import EmailAutomation
        client = EmailAutomation({"sender_email": self.email_entry.get().strip(),
                                  "sender_password": self.pass_entry.get()})
        if not self.email_checkbox.get() or not client.is_configured():
            messagebox.showwarning("Email", "Enable email and enter the sender and app password first.")
            return
        button.configure(state="disabled", text="Connecting…")

        def done(ok):
            if button.winfo_exists():
                button.configure(state="normal", text="Test connection")
                messagebox.showinfo("Email", "Connected. No message sent." if ok else
                                    "Could not connect. Check the network and sender credentials.")

        maintenance_job(self.app, client.test_email_connection, done, lambda error: done(False))

    def subject_controls(self,fac_card):
        ctk.CTkLabel(fac_card, text="Subjects and faculty", 
                    font=ctk.CTkFont(family=FONT_FAMILY, size=18, weight="bold"),
                    text_color=THEME_COLORS['primary']).pack(anchor="w", padx=20, pady=(20, 10))
        
        ctk.CTkLabel(fac_card, text="Each subject has its own roster and an optional report recipient.", 
                    text_color=THEME_COLORS['text_dim'], font=ctk.CTkFont(family=FONT_FAMILY)).pack(anchor="w", padx=20, pady=(0, 15))

        # Add New Subject Bar
        add_card = ctk.CTkFrame(fac_card, fg_color=THEME_COLORS['background'], corner_radius=14,
                               border_width=1, border_color=THEME_COLORS['border'])
        add_card.pack(fill="x", padx=20, pady=(0, 15))

        add_bar = ctk.CTkFrame(add_card, fg_color="transparent")
        add_bar.pack(fill="x", padx=10, pady=10)
        add_bar.columnconfigure(0, weight=2)
        add_bar.columnconfigure(1, weight=3)
        add_bar.columnconfigure(2, weight=0)

        self.new_sub_entry = ctk.CTkEntry(add_bar, placeholder_text="Subject name", height=44,
                                          font=ctk.CTkFont(family=FONT_FAMILY), border_color=THEME_COLORS['primary'])
        self.new_sub_entry.grid(row=0, column=0, padx=(0, 8), sticky="ew")

        self.new_email_entry = ctk.CTkEntry(add_bar, placeholder_text="Faculty Email (optional)", height=44,
                                            font=ctk.CTkFont(family=FONT_FAMILY), border_color=THEME_COLORS['primary'])
        self.new_email_entry.grid(row=0, column=1, padx=(0, 8), sticky="ew")

        saved_emails = self.app.settings_manager.get("faculty_emails")
        if not saved_emails or not isinstance(saved_emails, dict):
            saved_emails = {sub: "" for sub in get_all_subjects()}
        self.current_subjects = dict(saved_emails)
        self.fac_entries = {}

        self.subject_list_frame = ctk.CTkFrame(fac_card, fg_color="transparent")
        self.subject_list_frame.pack(fill="x", padx=20, pady=(0, 20))

        add_btn = ctk.CTkButton(add_bar, text="Add subject", command=self.add_subject, height=44,
                                font=ctk.CTkFont(family=FONT_FAMILY, weight="bold"),
                                fg_color=THEME_COLORS['primary'], hover_color=THEME_COLORS['primary_dark'],
                                text_color="white")
        keyboard_target(add_btn).grid(row=0, column=2, sticky="e")

        self.render_subject_rows()

    def render_subject_rows(self):
        for sub, entry in list(self.fac_entries.items()):
            try:
                if entry.winfo_exists():
                    self.current_subjects[sub] = entry.get().strip()
            except TclError:
                pass
        
        for child in self.subject_list_frame.winfo_children():
            child.destroy()
        self.fac_entries.clear()

        if not self.current_subjects:
            empty_lbl = ctk.CTkLabel(self.subject_list_frame, 
                                    text="No subjects configured. Add a subject above to get started.",
                                    text_color=THEME_COLORS['text_dim'],
                                    font=ctk.CTkFont(family=FONT_FAMILY, slant="italic"))
            empty_lbl.pack(pady=15)
            return

        self.subject_list_frame.columnconfigure(0, weight=0, minsize=140)
        self.subject_list_frame.columnconfigure(1, weight=1)
        self.subject_list_frame.columnconfigure(2, weight=0)

        for i, (sub, email_val) in enumerate(sorted(self.current_subjects.items())):
            ctk.CTkLabel(self.subject_list_frame, text=sub, anchor="w", wraplength=210, justify="left",
                        font=ctk.CTkFont(family=FONT_FAMILY, weight="bold", size=13),
                        text_color=THEME_COLORS['primary']).grid(row=i, column=0, padx=(0, 10), pady=6, sticky="w")
            
            entry = ctk.CTkEntry(self.subject_list_frame, placeholder_text="faculty@example.com", height=44,
                                font=ctk.CTkFont(family=FONT_FAMILY), border_color=THEME_COLORS['primary'])
            if email_val:
                entry.insert(0, email_val)
            entry.grid(row=i, column=1, padx=(0, 10), pady=6, sticky="ew")
            self.fac_entries[sub] = entry

            rm_btn = ctk.CTkButton(self.subject_list_frame, text="Remove", width=84, height=44,
                                  fg_color="#FFFEF9", hover_color="#FCE6DF",
                                  text_color=THEME_COLORS["danger"], font=ctk.CTkFont(size=13),
                                  border_width=0,
                                  command=lambda s=sub: self.remove_subject(s))
            keyboard_target(rm_btn).grid(row=i, column=2, pady=6, sticky="e")

    def add_subject(self):
        sub_name = self.new_sub_entry.get().strip() if self.new_sub_entry else ""
        if not sub_name:
            messagebox.showwarning("Empty Subject", "Please enter a subject name.")
            return
        try:
            sub_clean = filename_part(sub_name)
        except ValueError as exc:
            messagebox.showwarning("Invalid Name", str(exc))
            return
        if sub_clean.casefold() in {key.casefold() for key in self.current_subjects}:
            messagebox.showwarning("Duplicate Subject", f"Subject '{sub_clean}' already exists.")
            return
        
        email_val = self.new_email_entry.get().strip() if self.new_email_entry else ""
        self.current_subjects[sub_clean] = email_val
        self.new_sub_entry.delete(0, 'end')
        self.new_email_entry.delete(0, 'end')
        self.render_subject_rows()

    def remove_subject(self, target_sub):
        if messagebox.askyesno("Remove Subject", f"Remove '{target_sub}' from Settings?", default="no", parent=self.app):
            for sub, entry in list(self.fac_entries.items()):
                try:
                    if entry.winfo_exists():
                        self.current_subjects[sub] = entry.get().strip()
                except TclError:
                    pass
            self.current_subjects.pop(target_sub, None)
            self.fac_entries.pop(target_sub, None)
            self.render_subject_rows()

    def estimate_match(self):
        path = filedialog.askopenfilename(filetypes=[("Labelled scores", "*.csv")])
        if not path:
            return
        try:
            from core.attendance import conservative_trial
            curve, evaluation, reliability = threshold_trial(path, with_reliability=True)
            comparison = conservative_trial(path, Policy(**{
                k: float(e.get()) for k, e in self.cutoffs.items()})) if evaluation else None
        except (OSError, ValueError, csv.Error) as exc:
            messagebox.showerror("Calibration", str(exc))
            return
        from tabs.research import Calibration
        Calibration(self.app, self.cutoffs, curve, best_cutoff(curve), evaluation, reliability, comparison)

    def save_settings(self, *, notify=True):
        section = self.section
        field = None
        try:
            for section in self.builders:
                self.get_section(section)
            section = "Recognition"
            numbers = {}
            for key, field in self.cutoffs.items():
                try:
                    numbers[key] = float(field.get())
                except ValueError:
                    raise ValueError(f"Enter a number for {key}.") from None
            field = self.cutoffs["match"]
            policy = Policy(**numbers)
            section = "Lecture"
            try:
                duration_ok = 1 <= int(self.duration.get()) <= 1440
            except ValueError:
                duration_ok = False
            field = self.analysis_interval if duration_ok else self.duration
            slots = schedule_minutes(self.duration.get(), self.analysis_interval.get())
            duration, analysis = slots.stop, slots.step
            sources = self.original_sources if self.sources_hidden else self.sources.get("1.0", "end").strip()
            zones = self.zones.get("1.0", "end").strip()
            field = self.sources
            cameras = parse_sources(sources)
            field = self.zones
            parse_zones(zones, len(cameras))
            values = dict(
                recognition_policy=asdict(policy), email_enabled=self.email_checkbox.get() == 1,
                start_hidden=bool(self.start_hidden.get()),
                analysis_interval=analysis, duration=duration, sources=sources, zones=zones,
                mode=self.mode.get(), followups=bool(self.followups.get()),
                coverage_checks=bool(self.coverage_checks.get()), strict_timing=self.confirmation.get()=="Separated",
                roster_check=bool(self.roster_check.get()), photo_consensus=bool(self.photo_consensus.get()),
                guarded_timing=self.confirmation.get()=="Guarded",
                paired_timing=self.confirmation.get()=="Paired",
                retry_covered=bool(self.retry_covered.get()), retry_mirror=bool(self.retry_mirror.get()))
            section = "Email"
            sender = self.email_entry.get().strip()
            password = self.pass_entry.get().strip()
            field = self.pass_entry if sender and not password else self.email_entry
            if values["email_enabled"] and (not password or not valid_email(sender)):
                raise ValueError("Enter a sender email and app password before enabling email.")
            section = "Subjects"
            if self.new_sub_entry.get().strip() or self.new_email_entry.get().strip():
                field = self.new_sub_entry
                raise ValueError("Select Add subject or clear the new subject fields before saving.")
            fac_map = {}
            for sub in list(self.current_subjects.keys()):
                entry = self.fac_entries.get(sub)
                if entry and entry.winfo_exists():
                    fac_map[sub] = entry.get().strip()
                else:
                    fac_map[sub] = self.current_subjects.get(sub, "")
            for subject, recipient in fac_map.items():
                if recipient and not valid_email(recipient):
                    field = self.fac_entries[subject]
                    raise ValueError(f"Check the faculty email for {subject}.")
            values.update(faculty_emails=fac_map, subjects_configured=True,
                          sender_email=sender, sender_password=password)
            if sources != self.original_sources and plaintext_streams(cameras):
                if not messagebox.askyesno("Unencrypted camera stream",
                        "HTTP and RTSP can expose video and credentials on the network. "
                        "Prefer HTTPS or RTSPS. Save this source for use on a trusted network?",
                        default="no", parent=self.app):
                    self.select_section("Lecture")
                    return False
            self.app.settings_manager.update(values)
            self.original_sources = sources
            self.app.email_automation.sender_email = sender
            self.app.email_automation.sender_password = password
            config.TIMETABLE = fac_map

            if hasattr(self.app, 'live_capture_tab') and hasattr(self.app.live_capture_tab, 'subject_dropdown') and self.app.live_capture_tab.subject_dropdown and self.app.live_capture_tab.subject_dropdown.winfo_exists():
                self.app.live_capture_tab.set_subjects(fac_map)

            self.saved = {name: self.snapshot(name) for name in self.sections}
            if notify:
                messagebox.showinfo("Success", "Settings saved.", parent=self.app)
            logger.info("Settings saved successfully")
            return True
        except ValueError as exc:
            self.select_section(section)
            messagebox.showerror(f"Check {section} settings", str(exc), parent=self.app)
            if field is not None:
                self.body.update_idletasks()
                field.focus_set()
        except Exception as e:
            logger.error("Settings save failed (%s)", type(e).__name__)
            messagebox.showerror("Error", "Could not save settings. Check the Windows account and folder permissions.")
        return False
