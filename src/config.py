#!/usr/bin/env python3
"""
ClassSense desktop defaults. SettingsManager holds local overrides.
"""

import os
from pathlib import Path

# ====================================================================
# FOLDER STRUCTURE
# ====================================================================

# Base directory (project root)
BASE_DIR = Path(__file__).parent.parent.absolute()

# Data directories
DATA_DIR = BASE_DIR / "data"
IMAGES_DIR = DATA_DIR / "images"
STUDENT_DATASET_DIR = DATA_DIR / "student_dataset"
REPORTS_DIR = DATA_DIR / "reports"
LOGS_DIR = DATA_DIR / "logs"
ENCODINGS_DIR = DATA_DIR / "encodings"

# Ensure directories exist
for directory in [DATA_DIR, IMAGES_DIR, STUDENT_DATASET_DIR, REPORTS_DIR, LOGS_DIR, ENCODINGS_DIR]:
    directory.mkdir(parents=True, exist_ok=True)

# File paths
ENCODINGS_FILE = ENCODINGS_DIR / "face_encodings.pkl"

# ====================================================================
# CAMERA
# ====================================================================

CAMERA_INDEX = 0  # 0 matlab laptop ka webcam
CAMERA_WIDTH = 640
CAMERA_HEIGHT = 480
CAMERA_FPS = 30

# Image capture settings
IMAGE_FORMAT = "jpg"
IMAGE_QUALITY = 95  # Quality mast honi chahiye

# ====================================================================
# FACE RECOGNITION
# ====================================================================

# Legacy compatibility settings. Live recognition uses SCRFD and ArcFace.
FACE_DETECTION_MODEL = 'hog'

# Lower tolerance requires a closer match.
FACE_RECOGNITION_TOLERANCE = 0.6

# DeepFace Model: 'VGG-Face', 'Facenet', 'Facenet512', 'ArcFace'
# VGG-Face is stable, Facenet512 crashes on this system
DEEPFACE_MODEL = 'VGG-Face'

# Similarity threshold for ArcFace cosine similarity.
# Active recognition thresholds are defined by core.attendance.Policy.

# Face encoding jitters
FACE_ENCODING_JITTERS = 1

# Detector backend: 'opencv' (Fastest), 'ssd' (Fast), 'retinaface' (Slow, Accurate)
FACE_DETECTOR_BACKEND = 'retinaface'

# Minimum face size (pixels)
MIN_FACE_SIZE = 50

# ====================================================================
# EXPRESSION ESTIMATES
# ====================================================================

# Emotion backend
EMOTION_BACKEND = 'opencv'

# Emotion model
EMOTION_MODEL = 'MobileFaceNet'

# Expression labels
EMOTIONS = ['angry', 'disgust', 'fear', 'happy', 'sad', 'surprise', 'neutral']


# ====================================================================
# REPORT GENERATION SETTINGS
# ====================================================================

# Report format: 'txt', 'docx', or 'both'
REPORT_FORMAT = 'both'

# Report naming convention
REPORT_TIMESTAMP_FORMAT = "%Y-%m-%d_%H-%M-%S"

# Report charts
INCLUDE_EMOTION_CHARTS = True

# ====================================================================
# EMAIL AUTOMATION SETTINGS
# ====================================================================

# Email configuration
EMAIL_ENABLED = False

# SMTP settings (Gmail)
SMTP_SERVER = "smtp.gmail.com"
SMTP_PORT = 587
SMTP_USE_TLS = True

# Sender credentials (enter in Settings, never in source control)
SENDER_EMAIL = ""
SENDER_PASSWORD = ""

# Email subject template
EMAIL_SUBJECT_TEMPLATE = "Attendance Report - {subject} - {date}"

# Email body template
EMAIL_BODY_TEMPLATE = """
Dear Faculty,

Please find attached the attendance report for {subject} on {date}.

Session Details:
- Subject: {subject}
- Date: {date}
- Time: {time}
- Total Students: {total}
- Present: {present}
- Absent: {absent}
- Attendance Rate: {rate}%

Class Emotion Summary:
{emotion_summary}

Best regards,
ClassSense
"""

# ====================================================================
# TIMETABLE CONFIGURATION
# ====================================================================

# Default subjects
TIMETABLE = {
    "DBMS": "",
    "MP": "",
    "DAA": "",
    "DTS": "",
    "ED": "",
    "OE": "",
    "ADPL": "",
    "DBMSL": ""
}

# Unknown subjects have no recipient.
DEFAULT_FACULTY_EMAIL = ""

# ====================================================================
# DATA CLEANUP SETTINGS
# ====================================================================

# Retention in days
DATA_RETENTION_DAYS = 15

# Directories to cleanup
CLEANUP_DIRECTORIES = [IMAGES_DIR, LOGS_DIR]

# File extensions to cleanup
CLEANUP_FILE_EXTENSIONS = ['.jpg', '.png', '.log', '.txt', '.docx']

# ====================================================================
# EXPRESSION OVERLAY
# ====================================================================

# Update interval (seconds)
REALTIME_EMOTION_INTERVAL = 2

# Minimum confidence for emotions (0.0 to 1.0)
EMOTION_CONFIDENCE_THRESHOLD = 0.6

# Smoothing frames
EMOTION_SMOOTHING_FRAMES = 5

# Overlay transparency (0.0 to 1.0)
OVERLAY_TRANSPARENCY = 0.95

# ====================================================================
# SYSTEM
# ====================================================================

# Logging level
LOG_LEVEL = "INFO"  # DEBUG, INFO, WARNING, ERROR

# Performance
MAX_WORKERS = 4

# Session timeout (seconds)
SESSION_TIMEOUT = 300

# Auto-save interval (seconds)
AUTO_SAVE_INTERVAL = 60

# ====================================================================
# GUI SETTINGS
# ====================================================================

# Window settings
WINDOW_TITLE = "ClassSense | Classroom Attendance"
WINDOW_WIDTH = 1200
WINDOW_HEIGHT = 800
WINDOW_RESIZABLE = True

THEME_COLORS = {
    "background":"#EDEBE3", "surface":"#FFFEF9", "primary":"#21493E",
    "primary_dark":"#153D33", "secondary":"#546C61", "accent":"#DCEFE4",
    "success":"#18745B", "danger":"#C3353D", "warning":"#FFEDCD",
    "info":"#12634F", "text":"#1C302A", "text_dim":"#596B63", "border":"#DBDED4"
}

FONT_FAMILY = "Segoe UI"
FONT_SIZE_SMALL = 12
FONT_SIZE_NORMAL = 14
FONT_SIZE_LARGE = 18
FONT_SIZE_HEADING = 22
FONT_SIZE_TITLE = 30
FONT_SIZE_HERO = 42

# ====================================================================
# ADVANCED SETTINGS
# ====================================================================

# Performance
USE_GPU = False  # The bundled runtime only provides CPU inference.
PARALLEL_PROCESSING = True

# Debug mode
DEBUG_MODE = False

# Feature flags
ENABLE_LIVE_PREVIEW = True
ENABLE_EMOTION_TRACKING = False
ENABLE_AUTO_CLEANUP = True
ENABLE_NOTIFICATIONS = True

# ====================================================================
# HELPER FUNCTIONS
# ====================================================================

def get_faculty_email(subject):
    """Resolve the faculty address for a subject."""
    try:
        from settings_manager import SettingsManager
        sm = SettingsManager()
        saved = sm.get("faculty_emails")
        if saved and isinstance(saved, dict) and subject in saved and saved[subject]:
            return saved[subject]
    except (RuntimeError, OSError, ValueError):
        pass
    return TIMETABLE.get(subject, DEFAULT_FACULTY_EMAIL)

def get_all_subjects():
    """Read configured subjects, including an intentionally empty list."""
    try:
        from settings_manager import SettingsManager
        sm = SettingsManager()
        saved = sm.get("faculty_emails")
        if isinstance(saved, dict) and (saved or sm.get("subjects_configured")):
            return list(saved.keys())
    except (RuntimeError, OSError, ValueError):
        pass
    return list(TIMETABLE.keys())

def is_email_configured():
    """Check saved credentials without connecting to SMTP."""
    from email_automation import EmailAutomation
    from settings_manager import SettingsManager
    settings = SettingsManager()
    return bool(settings.get("email_enabled") and EmailAutomation(settings).is_configured())

# ====================================================================
# CONSTANTS
# ====================================================================

APP_NAME = "ClassSense"
APP_VERSION = "1.0.0"
APP_AUTHOR = "Om Bhamare"
APP_DESCRIPTION = "Classroom attendance and faculty review"

# Status messages
STATUS_READY = "Ready"
STATUS_PROCESSING = "Processing..."
STATUS_COMPLETE = "Complete"
STATUS_ERROR = "Error"

# ====================================================================
# EXPORT ALL
# ====================================================================

__all__ = [
    # Directories
    'BASE_DIR', 'DATA_DIR', 'IMAGES_DIR', 'STUDENT_DATASET_DIR',
    'REPORTS_DIR', 'LOGS_DIR', 'ENCODINGS_DIR', 'ENCODINGS_FILE',
    
    # Camera
    'CAMERA_INDEX', 'CAMERA_WIDTH', 'CAMERA_HEIGHT', 'CAMERA_FPS',
    'IMAGE_FORMAT', 'IMAGE_QUALITY',
    
    # Face Recognition
    'FACE_DETECTION_MODEL', 'FACE_RECOGNITION_TOLERANCE',
    'FACE_ENCODING_JITTERS', 'MIN_FACE_SIZE',
    'FACE_DETECTOR_BACKEND', 'DEEPFACE_MODEL',
    
    # Emotion Detection
    'EMOTION_BACKEND', 'EMOTION_MODEL', 'EMOTIONS',
    'EMOTION_CONFIDENCE_THRESHOLD', 'REALTIME_EMOTION_INTERVAL',
    'EMOTION_SMOOTHING_FRAMES', 'OVERLAY_TRANSPARENCY',
    
    # Reports
    'REPORT_FORMAT', 'REPORT_TIMESTAMP_FORMAT', 'INCLUDE_EMOTION_CHARTS',
    
    # Email
    'EMAIL_ENABLED', 'SMTP_SERVER', 'SMTP_PORT', 'SMTP_USE_TLS',
    'SENDER_EMAIL', 'SENDER_PASSWORD', 'EMAIL_SUBJECT_TEMPLATE',
    'EMAIL_BODY_TEMPLATE', 'TIMETABLE', 'DEFAULT_FACULTY_EMAIL',
    
    # Data Cleanup
    'DATA_RETENTION_DAYS', 'CLEANUP_DIRECTORIES', 'CLEANUP_FILE_EXTENSIONS',
    
    # System
    'LOG_LEVEL', 'MAX_WORKERS', 'SESSION_TIMEOUT', 'AUTO_SAVE_INTERVAL',
    
    # GUI
    'WINDOW_TITLE', 'WINDOW_WIDTH', 'WINDOW_HEIGHT', 'WINDOW_RESIZABLE',
    'THEME_COLORS', 'FONT_FAMILY', 'FONT_SIZE_NORMAL', 'FONT_SIZE_LARGE',
    'FONT_SIZE_HEADING', 'FONT_SIZE_TITLE',
    
    # Advanced
    'USE_GPU', 'PARALLEL_PROCESSING', 'DEBUG_MODE',
    'ENABLE_LIVE_PREVIEW', 'ENABLE_EMOTION_TRACKING',
    'ENABLE_AUTO_CLEANUP', 'ENABLE_NOTIFICATIONS',
    
    # Helpers
    'get_faculty_email', 'get_all_subjects', 'is_email_configured',
    
    # Constants
    'APP_NAME', 'APP_VERSION', 'APP_AUTHOR', 'APP_DESCRIPTION',
    'STATUS_READY', 'STATUS_PROCESSING', 'STATUS_COMPLETE', 'STATUS_ERROR',
]

# ====================================================================
