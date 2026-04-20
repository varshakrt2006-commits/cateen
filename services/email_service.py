"""Gmail SMTP helper using TLS (port 587)."""
from __future__ import annotations

import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText


def send_email(to: str, subject: str, message: str, html: str | None = None) -> None:
    """
    Send an email using Gmail SMTP.
    Uses SMTP_EMAIL and SMTP_APP_PASSWORD from the environment.
    """
    smtp_email = os.getenv("SMTP_EMAIL", "")
    app_password = os.getenv("SMTP_APP_PASSWORD", "")
    if not smtp_email or not app_password:
        raise RuntimeError("SMTP_EMAIL or SMTP_APP_PASSWORD is not configured")

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = smtp_email
    msg["To"] = to

    msg.attach(MIMEText(message, "plain", "utf-8"))
    if html:
        msg.attach(MIMEText(html, "html", "utf-8"))

    with smtplib.SMTP("smtp.gmail.com", 587) as server:
        server.starttls()
        server.login(smtp_email, app_password)
        server.sendmail(smtp_email, to, msg.as_string())
