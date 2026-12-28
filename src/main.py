#!/usr/bin/env python3
"""
ClassSense desktop application.
"""

import os
from concurrent.futures import ThreadPoolExecutor
import ui
import logging
from logging.handlers import RotatingFileHandler
from datetime import datetime
import customtkinter as ctk
from tkinter import messagebox

# Backend modules
from face_recognition_module import FaceRecognitionModule
from report_generator import ReportGenerator
from email_automation import EmailAutomation
from core.history import History
from settings_manager import SettingsManager
from config import *

# Tab modules
from tabs import (
    DashboardTab,
    LiveCaptureTab,
    EnrollmentTab,
    StudentsTab,
    ReportsTab,
    SettingsTab,
    CleanupTab,
    SELECT_SUBJECT_PLACEHOLDER
)

# Logging setup
logging.basicConfig(level=logging.INFO, 
                   format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
                   handlers=[
                       RotatingFileHandler(os.path.join(LOGS_DIR, "app.log"), maxBytes=5_000_000, backupCount=3, encoding="utf8"),
                       logging.StreamHandler()
                   ])

logger = logging.getLogger(__name__)

# Appearance configuration
ctk.set_appearance_mode("Light")
ctk.set_default_color_theme("green")


class AttendanceApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        # Window Setup
        self.title(WINDOW_TITLE)
        scale = self._get_window_scaling()
        w = int((self.winfo_screenwidth()-30)/scale)
        h = int((self.winfo_screenheight()-100)/scale)
        fit = min(1.0, w/1000, h/600)
        if fit < 1:
            ctk.set_widget_scaling(fit)
            ctk.set_window_scaling(fit)
        self.geometry(f"{min(WINDOW_WIDTH,int(w/fit))}x{min(WINDOW_HEIGHT,int(h/fit))}")
        self.minsize(990,590)
        ui.setup(self)

        # Grid layout
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        
        # Core backend services
        self.face_recognition = FaceRecognitionModule()
        self.report_generator = ReportGenerator()
        self.settings_manager = SettingsManager()
        self.email_automation = EmailAutomation(self.settings_manager)
        self.history = History(REPORTS_DIR)
        self.expiry_timer = self.after(3000, self.expire_evidence)
        self.maintenance = ThreadPoolExecutor(max_workers=1,thread_name_prefix="register-care")
        self.care_job = None
        self.care_timer = self.after(5000, self.maintain_register)
        
        # Application state
        self.camera_active = False
        self.last_attendance = {}
        self.current_page = None
        
        # Subject & Session State (Default: No subject selected at start)
        self.subject_var = ctk.StringVar(value=SELECT_SUBJECT_PLACEHOLDER)
        
        # Tab instances
        self.dashboard_tab = DashboardTab(self)
        self.live_capture_tab = LiveCaptureTab(self)
        self.enrollment_tab = EnrollmentTab(self)
        self.students_tab = StudentsTab(self)
        self.reports_tab = ReportsTab(self)
        self.settings_tab = SettingsTab(self)
        self.cleanup_tab = CleanupTab(self)

        # Layout Setup
        self.board_mode = False
        self.create_sidebar()
        self.bind("<F11>",self.toggle_board)
        self.bind("<Escape>",lambda event: self.toggle_board(event) if self.board_mode else None)
        self.pages = {}
        self.preparing = {}
        self.main_frame = None

        # Initial view: Dashboard
        self.warm_timer = None
        self.warm_queue = [("live_capture",self.live_capture_tab),("enrollment",self.enrollment_tab)]
        self.show_dashboard()
        self.protocol("WM_DELETE_WINDOW", self.close_window)

    def toggle_board(self,event=None):
        if self.grab_current() is not None:
            return
        self.board_mode = not self.board_mode
        self.attributes("-fullscreen",self.board_mode)
        self.board_button.configure(text="Exit full screen" if self.board_mode else "Full screen")
        scale = ctk.ScalingTracker.get_widget_scaling(self)
        roomy = self.board_mode and self.winfo_screenheight()/scale >= 650
        for button,icon,label in self.nav_buttons.values():
            button.configure(height=52 if roomy else 44)
            label.configure(font=ui.font(17 if self.board_mode else 15,family="Segoe UI Semibold"))
        ui.ttk.Style(self).configure("Treeview",rowheight=round((52 if self.board_mode else 38)*scale),
                                     font=("Segoe UI",-round((16 if self.board_mode else 14)*scale)))

    def create_sidebar(self):
        ui.sidebar(self)

    def page_version(self,key):
        """Invalidate only pages whose underlying data changed between visits."""
        def stamp(path):
            try:
                stat = path.stat()
                return stat.st_mtime_ns,stat.st_size
            except (AttributeError,OSError):
                return None

        if key=="settings":
            return self.settings_manager.revision
        today = datetime.now().date()
        if key=="reports":
            return today,stamp(self.history.reports),self.reports_tab.period
        if key=="cleanup":
            return today,stamp(self.history.reports),stamp(self.history.reports / "scores"),stamp(self.history.path)
        engine = self.face_recognition
        registry = engine.registry
        register = (registry,stamp(getattr(registry,"path",None)),len(engine.db.data))
        if key=="dashboard":
            return today,stamp(self.history.path),register
        if key=="live_capture":
            return register,self.settings_manager.revision,stamp(self.live_capture_tab.roster_file)
        return register

    def navigate(self,key,command):
        # Buttons and shortcuts never reload the active page. Data changes can
        # still request an explicit refresh through the show_* methods.
        if self.current_page==key or self.grab_current() is not None:
            return
        # Give immediate feedback on first visits without changing the active route.
        ui.nav_state(self,pressed=key)
        self.sidebar_frame.update_idletasks()
        try:
            command()
        finally:
            ui.nav_state(self)

    def page_frame(self):
        frame = ctk.CTkFrame(self,corner_radius=22,fg_color=ui.SURFACE,
                             border_width=1,border_color=ui.LINE)
        frame.grid_rowconfigure(0,weight=1)
        frame.grid_columnconfigure(0,weight=1)
        return frame

    def prepare_next_section(self):
        """Build small groups of controls on Tk's thread while Lectures is idle."""
        self.warm_timer = None
        while self.warm_queue and self.warm_queue[0][0] in self.pages:
            self.warm_queue.pop(0)
        if not self.warm_queue:
            return
        if self.current_page!="dashboard":
            return
        if self.grab_current() or not self.winfo_viewable():
            self.warm_timer = self.after(650,self.prepare_next_section)
            return
        key,tab = self.warm_queue[0]
        if key not in self.preparing:
            frame = self.page_frame()
            self.preparing[key] = frame,self.page_version(key),tab.build_sections(frame)
        frame,version,steps = self.preparing[key]
        try:
            next(steps)
        except StopIteration:
            self.pages[key] = frame,version
            del self.preparing[key]
            self.warm_queue.pop(0)
        except Exception:
            logger.exception("Could not prepare %s",key)
            del self.preparing[key]
            self.warm_queue.pop(0)
            frame.destroy()
        self.warm_timer = self.after(24,self.prepare_next_section)

    def _show_page(self,key,tab):
        live = self.live_capture_tab
        if live.lecture or live.busy:
            messagebox.showinfo("Lecture in progress", "Stop the lecture and wait for its report before switching tabs.")
            return
        previous = self.main_frame
        old = self.current_page
        if old == "settings" and not self.settings_tab.confirm_leave():
            return
        if old=="enrollment":
            if not self.enrollment_tab.confirm_discard():
                return
            self.enrollment_tab.leave()
        if old=="live_capture":
            live.stop_preview()
            live.cancel_reset()
            if not live.activity.winfo_manager():
                live.toggle_expressions()
            live.reset_expressions(disable=True)

        version = self.page_version(key)
        cached,stamp = self.pages.get(key,(None,None))
        reuse = cached is not None and key!=old and stamp==version
        if reuse:
            frame = cached
            if key=="live_capture":
                live.on_subject_selected(self.subject_var.get())
        else:
            frame,started,steps = self.preparing.pop(key,(None,None,None))
            if frame is not None and started!=version:
                steps.close()
                frame.destroy()
                frame = None
            try:
                if frame is None:
                    frame = self.page_frame()
                    tab.render(frame)
                else:
                    for _ in steps:
                        pass
            except Exception:
                frame.destroy()
                raise

        # Lay out behind the current sheet, then swap without a blank frame.
        if previous is not None:
            frame.lower(previous)
        frame.grid(row=0,column=1,sticky="nsew",padx=(0,12),pady=12)
        if previous is not None:
            frame.update_idletasks()
        self.current_page = key
        self.main_frame = frame
        self.pages[key] = frame,version
        frame.lift()
        self.focus_set()
        ui.nav_state(self)
        if previous is not None:
            previous.grid_remove()
        if not reuse and cached is not None:
            cached.destroy()
        if old=="settings" and key!=old:
            settings = self.settings_tab
            if settings.changes() or (not settings.sources_hidden and "://" in settings.sources.get("1.0","end")):
                # Do not redisplay a revealed stream address on the smartboard.
                self.pages.pop(old)[0].destroy()
            elif settings.section in ("Email","Subjects"):
                settings.select_section("Lecture")

    def show_dashboard(self):
        self._show_page("dashboard",self.dashboard_tab)
        if self.current_page=="dashboard" and self.warm_queue and self.warm_timer is None:
            self.warm_timer = self.after(300,self.prepare_next_section)

    def show_live_capture(self):
        self._show_page("live_capture",self.live_capture_tab)

    def show_enrollment(self):
        self._show_page("enrollment",self.enrollment_tab)

    def show_student_database(self):
        self._show_page("students",self.students_tab)

    def show_reports(self):
        self._show_page("reports",self.reports_tab)

    def show_settings(self):
        self._show_page("settings",self.settings_tab)

    def show_cleanup(self):
        self._show_page("cleanup",self.cleanup_tab)

    # ================= DELEGATE HELPERS =================

    def auto_start_camera(self):
        self.live_capture_tab.auto_start_camera()

    def stop_camera(self):
        self.live_capture_tab.stop_camera()

    def stop_enrollment_camera(self):
        self.enrollment_tab.stop_enrollment_camera()

    def maintain_register(self):
        engine = self.face_recognition
        if hasattr(engine,"terms") and (not self.care_job or self.care_job.done()):
            self.care_job = self.maintenance.submit(self.care_for_terms,engine.terms,engine.registry)
        self.care_timer = self.after(600000,self.maintain_register)

    @staticmethod
    def care_for_terms(terms, active):
        from core.register_backup import prune, save_backup
        try:
            active.removed()
            save_backup(active,automatic=True)
            for name in terms.names():
                if name!=(active.term or "Main register"):
                    other = terms.open(name)
                    other.removed()
                    prune(other)
        except Exception:
            logger.exception("Automatic register maintenance failed")

    def expire_evidence(self):
        from ui import maintenance_job
        tab = self.live_capture_tab
        if tab.lecture or tab.busy:
            self.expiry_timer = self.after(60000, self.expire_evidence)
            return
        self.expiry_timer = self.after(24 * 60 * 60 * 1000, self.expire_evidence)

        def finished(result):
            removed, failed = result
            if self.current_page == "cleanup":
                self.show_cleanup()
            if failed:
                logger.warning("Could not expire %d evidence files", len(failed))

        maintenance_job(self, self.history.purge, finished,
                        lambda error: logger.warning("Evidence cleanup failed (%s)", type(error).__name__))

    def close_window(self):
        tab = self.live_capture_tab
        if tab.lecture or tab.busy:
            messagebox.showinfo("Lecture in progress", "Stop the lecture and wait for its report before closing.")
            return
        if self.current_page == "settings" and not self.settings_tab.confirm_leave():
            return False
        if self.current_page == "enrollment":
            if not self.enrollment_tab.confirm_discard():
                return False
            self.enrollment_tab.leave()
        tab.stop_preview()
        if self.warm_timer is not None:
            self.after_cancel(self.warm_timer)
        for _,_,steps in self.preparing.values():
            steps.close()
        for timer in (self.expiry_timer, getattr(self, "nav_timer", None)):
            if timer is not None:
                self.after_cancel(timer)
        self.after_cancel(self.care_timer)
        self.maintenance.shutdown(wait=False,cancel_futures=True)
        tab.worker.shutdown(wait=False, cancel_futures=True)
        self.enrollment_tab.worker.shutdown(wait=False, cancel_futures=True)
        self.destroy()


def run():
    # Another instance could mistake a running lecture for an interrupted one.
    import msvcrt
    from tkinter import messagebox as native_dialog
    with (DATA_DIR / "classsense.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            native_dialog.showwarning("ClassSense", "This workspace is already in use. Open the existing window.")
            return
        app = AttendanceApp()
        app.mainloop()


if __name__ == "__main__":
    run()
