"""Send faculty reports only after explicit configuration."""
from datetime import date
from email.message import EmailMessage
import logging
from pathlib import Path
import smtplib
import ssl

from config import (SMTP_SERVER, SMTP_PORT, SENDER_EMAIL, SENDER_PASSWORD,
                    EMAIL_ENABLED, EMAIL_SUBJECT_TEMPLATE, get_faculty_email)
from core.inputs import valid_email

logger = logging.getLogger(__name__)


class EmailAutomation:
    def __init__(self, settings_manager=None):
        self.smtp_server, self.smtp_port = SMTP_SERVER, SMTP_PORT
        self.settings_manager = settings_manager
        self.sender_email = settings_manager.get("sender_email") if settings_manager else SENDER_EMAIL
        self.sender_password = settings_manager.get("sender_password") if settings_manager else SENDER_PASSWORD

    def update_credentials(self, email, password):
        if self.settings_manager:
            self.settings_manager.update({"sender_email": email, "sender_password": password})
        self.sender_email, self.sender_password = email, password

    def is_configured(self):
        return bool(valid_email(self.sender_email) and self.sender_email != "your.email@gmail.com"
                    and isinstance(self.sender_password, str) and self.sender_password.strip()
                    and self.sender_password != "your_app_password")

    def _deliver(self, message=None):
        if not self.is_configured():
            return False
        try:
            with smtplib.SMTP(self.smtp_server, self.smtp_port, timeout=25) as server:
                server.starttls(context=ssl.create_default_context())
                server.login(self.sender_email, self.sender_password)
                if message is not None:
                    return not server.send_message(message)
            return True
        except (OSError, ValueError, smtplib.SMTPException) as exc:
            logger.warning("SMTP failed (%s)", type(exc).__name__)
            return False

    def test_email_connection(self):
        return self._deliver()

    def send_attendance_report(self, subject, report_files, recipient_email=None, custom_body=None):
        recipient = get_faculty_email(subject) if recipient_email is None else recipient_email
        today = date.today().isoformat()
        title = EMAIL_SUBJECT_TEMPLATE.format(subject=subject, date=today)
        if not report_files:
            return False
        return self.send_custom_email(recipient, title, custom_body or
            f"Attached is the ClassSense attendance report for {subject} on {today}.", report_files)

    def send_custom_email(self, recipient_email, subject_line, body, attachments=None):
        enabled = self.settings_manager.get("email_enabled") if self.settings_manager else EMAIL_ENABLED
        if not enabled or not self.is_configured() or not valid_email(recipient_email):
            return False
        try:
            msg = EmailMessage()
            msg["From"], msg["To"], msg["Subject"] = self.sender_email, recipient_email, subject_line
            msg.set_content(body)
            if isinstance(attachments, (str, Path)):
                attachments = [attachments]
            for name in attachments or ():
                path = Path(name)
                msg.add_attachment(path.read_bytes(), maintype="application",
                                   subtype="octet-stream", filename=path.name)
            return self._deliver(msg)
        except (OSError, TypeError, ValueError) as exc:
            logger.warning("Cannot prepare message (%s)", type(exc).__name__)
            return False
