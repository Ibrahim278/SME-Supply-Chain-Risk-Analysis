"""Email service for transactional emails (FR2: password reset)."""
from __future__ import annotations

import logging
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

logger = logging.getLogger("backend.email")


def send_password_reset_email(to_email: str, reset_link: str, smtp_host: str,
                               smtp_port: int, smtp_user: str, smtp_password: str,
                               smtp_from: str, smtp_tls: bool) -> None:
    """
    Send a password-reset email.

    Falls back to logging the link when SMTP is not configured (dev mode).
    """
    if not smtp_host:
        # Dev fallback — log link instead of sending email
        logger.info(
            "========== PASSWORD RESET LINK (dev mode — SMTP not configured) ==========\n"
            "To: %s\nLink: %s\n"
            "==========================================================================",
            to_email, reset_link,
        )
        return

    msg = MIMEMultipart("alternative")
    msg["Subject"] = "Reset your SME2 password"
    msg["From"] = smtp_from
    msg["To"] = to_email

    text_body = f"""\
You requested a password reset for your SME2 account.

Click the link below (valid for 1 hour):
{reset_link}

If you did not request a reset, you can safely ignore this email.
"""
    html_body = f"""\
<html><body>
<h2>Password Reset</h2>
<p>You requested a password reset for your SME2 account.</p>
<p><a href="{reset_link}" style="padding:10px 20px;background:#3b82f6;color:#fff;border-radius:6px;text-decoration:none;">Reset Password</a></p>
<p style="color:#6b7280;font-size:12px;">Link expires in 1 hour. If you did not request this, ignore the email.</p>
</body></html>
"""
    msg.attach(MIMEText(text_body, "plain"))
    msg.attach(MIMEText(html_body, "html"))

    try:
        if smtp_tls:
            server = smtplib.SMTP(smtp_host, smtp_port)
            server.starttls()
        else:
            server = smtplib.SMTP_SSL(smtp_host, smtp_port)

        if smtp_user and smtp_password:
            server.login(smtp_user, smtp_password)

        server.sendmail(smtp_from, [to_email], msg.as_string())
        server.quit()
        logger.info("Password reset email sent to %s", to_email)
    except Exception as exc:
        logger.error("Failed to send reset email to %s: %s", to_email, exc)
        raise
