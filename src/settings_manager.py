import json
import pywintypes
from tempfile import NamedTemporaryFile
import os
import logging

from pathlib import Path
from core.protection import encode_setting, decode_setting

SETTINGS_FILE = Path(__file__).resolve().parents[1] / "settings.json"

DEFAULT_SETTINGS = {
    "start_hidden": False,
    "analysis_interval": 10,  # Minutes
    "attendance_interval": 60, # Minutes
    "email_enabled": False,
    "theme": "Dark",
    "faculty_emails": {},
    "sender_email": "",
    "sender_password": "",
}

class SettingsManager:
    """Persist local settings under the current Windows account."""
    
    def __init__(self):
        self.revision = 0
        self.settings = DEFAULT_SETTINGS.copy()
        self.load_settings()

    def load_settings(self):
        """Load and validate the stored settings."""
        if os.path.exists(SETTINGS_FILE):
            try:
                with open(SETTINGS_FILE, 'r', encoding='utf-8-sig') as f:
                    data = json.load(f)
                    if not isinstance(data, dict):
                        raise ValueError("Expected a settings object.")
                    for key in ("sender_password", "sources"):
                        if key in data:
                            data[key] = decode_setting(data[key])
                    self.settings.update(data)
            except (ValueError, TypeError, OSError, pywintypes.error) as e:
                raise RuntimeError("Could not load settings. Use the original Windows account or restore settings.json.") from e

    def save_settings(self):
        """Replace the file only after the write succeeds."""
        data = dict(self.settings)
        for key in ("sender_password", "sources"):
            if key in data:
                data[key] = encode_setting(data[key])
        with NamedTemporaryFile(dir=SETTINGS_FILE.parent, delete=False) as stream:
            temp = SETTINGS_FILE.parent / stream.name
        try:
            temp.write_text(json.dumps(data, indent=4), encoding="utf8")
            temp.replace(SETTINGS_FILE)
        finally:
            temp.unlink(missing_ok=True)

    def get(self, key):
        """Read a value or its default."""
        return self.settings.get(key, DEFAULT_SETTINGS.get(key))

    def set(self, key, value):
        """Save one setting."""
        self.update({key: value})

    def update(self, values):
        previous = self.settings
        self.settings = {**previous, **values}
        try:
            self.save_settings()
            self.revision += 1
        except Exception:
            self.settings = previous
            raise
