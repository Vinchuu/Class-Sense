#!/usr/bin/env python3
"""
Smart Attendance System - Modern GUI
Om Bhamare's Smart System
Modular Multi-Tab Architecture
"""

import os
from concurrent.futures import ThreadPoolExecutor
import ui
import logging
from datetime import datetime
import customtkinter as ctk
import custom_dialogs as messagebox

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
                       logging.FileHandler(os.path.join(LOGS_DIR, "app.log")),
                       logging.StreamHandler()
                   ])

logger = logging.getLogger(__name__)

# Appearance configuration
ctk.set_appearance_mode("Light")
ctk.set_default_color_theme("blue")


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
        self.after(3000, self.expire_evidence)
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
        self.create_main_area()

        # Initial view: Dashboard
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
            button.configure(height=52 if roomy else 42)
            label.configure(font=ui.font(17 if self.board_mode else 15,family="Segoe UI Semibold"))
        ui.ttk.Style(self).configure("Treeview",rowheight=round((52 if self.board_mode else 38)*scale),
                                     font=("Segoe UI",-round((16 if self.board_mode else 14)*scale)))

    def create_sidebar(self):
        ui.sidebar(self)

    def create_main_area(self):
        """Creates the central main container frame for tabs"""
        self.main_frame = ctk.CTkFrame(self, corner_radius=20, fg_color="white",border_width=1,border_color="#E5E7EE")
        self.main_frame.grid(row=0, column=1, sticky="nsew", padx=(0,10), pady=10)
        self.main_frame.grid_rowconfigure(0, weight=1)
        self.main_frame.grid_columnconfigure(0, weight=1)

    def clear_content(self):
        """Cleans up active camera feeds and resets grid layout when switching tabs"""
        if self.live_capture_tab.lecture or self.live_capture_tab.busy:
            messagebox.showinfo("Lecture in progress", "Stop the lecture and wait for its report before switching tabs.")
            return False
        if self.current_page == "enrollment":
            if not self.enrollment_tab.confirm_discard():
                return False
            self.enrollment_tab.leave()
        if self.current_page == "live_capture":
            self.live_capture_tab.stop_preview()
            self.live_capture_tab.cancel_reset()

        for col in range(3):
            self.main_frame.grid_columnconfigure(col, weight=0)
        self.main_frame.grid_rowconfigure(0, weight=1)
        
        for widget in self.main_frame.winfo_children():
            widget.destroy()
        return True

    # ================= TAB ROUTING =================

    def show_dashboard(self):
        if not self.clear_content():
            return
        self.current_page = "dashboard"
        ui.nav_state(self)
        self.dashboard_tab.render(self.main_frame)

    def show_live_capture(self):
        if not self.clear_content():
            return
        self.current_page = "live_capture"
        ui.nav_state(self)
        self.live_capture_tab.render(self.main_frame)

    def show_enrollment(self):
        if not self.clear_content():
            return
        self.current_page = "enrollment"
        ui.nav_state(self)
        self.enrollment_tab.render(self.main_frame)

    def show_student_database(self):
        if not self.clear_content():
            return
        self.current_page = "students"
        ui.nav_state(self)
        self.students_tab.render(self.main_frame)

    def show_reports(self):
        if not self.clear_content():
            return
        self.current_page = "reports"
        ui.nav_state(self)
        self.reports_tab.render(self.main_frame)

    def show_settings(self):
        if not self.clear_content():
            return
        self.current_page = "settings"
        ui.nav_state(self)
        self.settings_tab.render(self.main_frame)

    def show_cleanup(self):
        if not self.clear_content():
            return
        self.current_page = "cleanup"
        ui.nav_state(self)
        self.cleanup_tab.render(self.main_frame)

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
        try:
            removed, failed = self.history.purge()
            if failed:
                logger.warning("Could not expire %d evidence files", len(failed))
        except Exception:
            logger.exception("Evidence retention check failed")
        finally:
            self.after(24 * 60 * 60 * 1000, self.expire_evidence)

    def close_window(self):
        tab = self.live_capture_tab
        if tab.lecture or tab.busy:
            messagebox.showinfo("Lecture in progress", "Stop the lecture and wait for its report before closing.")
            return
        if self.current_page == "enrollment":
            if not self.enrollment_tab.confirm_discard():
                return False
            self.enrollment_tab.leave()
        tab.stop_preview()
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
