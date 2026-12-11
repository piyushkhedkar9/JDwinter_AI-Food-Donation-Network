import smtplib
from email.message import EmailMessage
from flask import current_app

from app import db
from app.models import OutboxEmail


def send_email(recipient: str, subject: str, body_text: str, body_html: str) -> None:
    """Send email via SMTP if configured; otherwise record in outbox table and print to console."""
    smtp_host = current_app.config.get("SMTP_HOST", "").strip()
    smtp_port = int(current_app.config.get("SMTP_PORT", 587))
    smtp_user = current_app.config.get("SMTP_USER", "").strip()
    smtp_password = current_app.config.get("SMTP_PASSWORD", "")
    mail_from = current_app.config.get("MAIL_FROM", "no-reply@foodbridge.local")

    # Always store in outbox in non-production for testability & auditability
    if not current_app.config.get("IS_PRODUCTION", False):
        db.session.add(
            OutboxEmail(
                recipient=recipient,
                subject=subject,
                body_text=body_text,
                body_html=body_html,
            )
        )
        db.session.commit()

    if not smtp_host:
        print(f"[FoodBridge Mail Outbox] To: {recipient} | Subject: {subject}\n{body_text}\n")
        return

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = mail_from
    msg["To"] = recipient
    msg.set_content(body_text)
    msg.add_alternative(body_html, subtype="html")

    with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as server:
        if smtp_user:
            server.starttls()
            server.login(smtp_user, smtp_password)
        server.send_message(msg)


def send_verification_email(recipient: str, full_name: str, token: str) -> None:
    base_url = current_app.config.get("APP_BASE_URL", "http://127.0.0.1:5000").rstrip("/")
    verify_url = f"{base_url}/verify-email?token={token}"
    subject = "Verify your FoodBridge email address"
    body_text = (
        f"Hello {full_name},\n\n"
        f"Please verify your FoodBridge email within 24 hours by opening:\n{verify_url}\n\n"
        f"Verification token: {token}\n"
    )
    body_html = (
        f"<p>Hello <strong>{full_name}</strong>,</p>"
        f"<p>Please verify your FoodBridge email within 24 hours:</p>"
        f"<p><a href=\"{verify_url}\">Verify Email Address</a></p>"
        f"<p>If the link does not open, use token: <code>{token}</code></p>"
    )
    send_email(recipient, subject, body_text, body_html)


def send_password_reset_email(recipient: str, full_name: str, token: str) -> None:
    base_url = current_app.config.get("APP_BASE_URL", "http://127.0.0.1:5000").rstrip("/")
    reset_url = f"{base_url}/reset-password?token={token}"
    subject = "Reset your FoodBridge password"
    body_text = (
        f"Hello {full_name},\n\n"
        f"Use this single-use link within 30 minutes to reset your password:\n{reset_url}\n\n"
        f"Reset token: {token}\n"
    )
    body_html = (
        f"<p>Hello <strong>{full_name}</strong>,</p>"
        f"<p>Use this single-use link within 30 minutes to reset your password:</p>"
        f"<p><a href=\"{reset_url}\">Reset Password</a></p>"
        f"<p>Reset token: <code>{token}</code></p>"
    )
    send_email(recipient, subject, body_text, body_html)
