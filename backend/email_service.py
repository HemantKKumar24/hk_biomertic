import html
import logging
import smtplib
from abc import ABC, abstractmethod
from email.message import EmailMessage
from typing import Any

import httpx

from config import ConfigurationError, get_settings

logger = logging.getLogger("gym.email")


class EmailDeliveryError(RuntimeError):
    """Raised when an email provider fails to deliver a message."""


class EmailProvider(ABC):
    @abstractmethod
    def send(
        self,
        *,
        to_email: str,
        subject: str,
        html_body: str,
        text_body: str,
        reply_to: str | None = None,
    ) -> None:
        raise NotImplementedError


class DisabledEmailProvider(EmailProvider):
    def send(
        self,
        *,
        to_email: str,
        subject: str,
        html_body: str,
        text_body: str,
        reply_to: str | None = None,
    ) -> None:
        # Never log raw tokens, passwords, or full bodies containing setup links
        logger.warning("Email provider is disabled; skipped email '%s' to %s", subject, to_email)


class SMTPProvider(EmailProvider):
    def __init__(self, *, host: str, port: int, username: str, password: str, from_email: str, from_name: str):
        if not host or not from_email:
            raise ConfigurationError("SMTP_HOST and EMAIL_FROM are required for SMTP email delivery.")
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.from_email = from_email
        self.from_name = from_name

    def send(
        self,
        *,
        to_email: str,
        subject: str,
        html_body: str,
        text_body: str,
        reply_to: str | None = None,
    ) -> None:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = f"{self.from_name} <{self.from_email}>"
        msg["To"] = to_email
        if reply_to:
            msg["Reply-To"] = reply_to
        msg.set_content(text_body)
        msg.add_alternative(html_body, subtype="html")
        try:
            with smtplib.SMTP(self.host, self.port, timeout=15) as server:
                server.ehlo()
                if self.port != 25:
                    server.starttls()
                    server.ehlo()
                if self.username and self.password:
                    server.login(self.username, self.password)
                server.send_message(msg)
        except Exception as exc:
            raise EmailDeliveryError(f"SMTP delivery failed: {exc.__class__.__name__}") from exc


class ResendProvider(EmailProvider):
    def __init__(self, *, api_key: str, from_email: str, from_name: str):
        if not api_key or not from_email:
            raise ConfigurationError("RESEND_API_KEY and EMAIL_FROM are required for Resend.")
        self.api_key = api_key
        self.from_email = from_email
        self.from_name = from_name

    def send(
        self,
        *,
        to_email: str,
        subject: str,
        html_body: str,
        text_body: str,
        reply_to: str | None = None,
    ) -> None:
        payload: dict[str, object] = {
            "from": f"{self.from_name} <{self.from_email}>",
            "to": [to_email],
            "subject": subject,
            "html": html_body,
            "text": text_body,
        }
        if reply_to:
            payload["reply_to"] = reply_to
        resp = httpx.post(
            "https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json=payload,
            timeout=15,
        )
        if resp.status_code >= 400:
            err_name = ""
            try:
                body = resp.json()
                if isinstance(body, dict) and isinstance(body.get("name"), str):
                    err_name = body["name"][:60]
            except ValueError:
                pass
            suffix = f" ({err_name})" if err_name else ""
            raise EmailDeliveryError(f"Resend returned HTTP {resp.status_code}{suffix}")


class BrevoProvider(EmailProvider):
    def __init__(self, *, api_key: str, from_email: str, from_name: str):
        if not api_key or not from_email:
            raise ConfigurationError("BREVO_API_KEY and EMAIL_FROM are required for Brevo.")
        self.api_key = api_key
        self.from_email = from_email
        self.from_name = from_name

    def send(
        self,
        *,
        to_email: str,
        subject: str,
        html_body: str,
        text_body: str,
        reply_to: str | None = None,
    ) -> None:
        payload: dict[str, object] = {
            "sender": {"name": self.from_name, "email": self.from_email},
            "to": [{"email": to_email}],
            "subject": subject,
            "htmlContent": html_body,
            "textContent": text_body,
        }
        if reply_to:
            payload["replyTo"] = {"email": reply_to}
        resp = httpx.post(
            "https://api.brevo.com/v3/smtp/email",
            headers={"api-key": self.api_key, "accept": "application/json"},
            json=payload,
            timeout=15,
        )
        if resp.status_code >= 400:
            err_code = ""
            try:
                body = resp.json()
                if isinstance(body, dict) and isinstance(body.get("code"), str):
                    err_code = body["code"][:60]
            except ValueError:
                pass
            suffix = f" ({err_code})" if err_code else ""
            raise EmailDeliveryError(f"Brevo returned HTTP {resp.status_code}{suffix}")


class SendGridProvider(EmailProvider):
    def __init__(self, *, api_key: str, from_email: str, from_name: str):
        if not api_key or not from_email:
            raise ConfigurationError("SENDGRID_API_KEY and EMAIL_FROM are required for SendGrid.")
        self.api_key = api_key
        self.from_email = from_email
        self.from_name = from_name

    def send(
        self,
        *,
        to_email: str,
        subject: str,
        html_body: str,
        text_body: str,
        reply_to: str | None = None,
    ) -> None:
        payload: dict[str, object] = {
            "personalizations": [{"to": [{"email": to_email}]}],
            "from": {"email": self.from_email, "name": self.from_name},
            "subject": subject,
            "content": [
                {"type": "text/plain", "value": text_body},
                {"type": "text/html", "value": html_body},
            ],
        }
        if reply_to:
            payload["reply_to"] = {"email": reply_to}
        resp = httpx.post(
            "https://api.sendgrid.com/v3/mail/send",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json=payload,
            timeout=15,
        )
        if resp.status_code >= 400:
            raise EmailDeliveryError(f"SendGrid returned HTTP {resp.status_code}")


class PostmarkProvider(EmailProvider):
    def __init__(self, *, server_token: str, from_email: str, from_name: str):
        if not server_token or not from_email:
            raise ConfigurationError("POSTMARK_SERVER_TOKEN and EMAIL_FROM are required for Postmark.")
        self.server_token = server_token
        self.from_email = from_email
        self.from_name = from_name

    def send(
        self,
        *,
        to_email: str,
        subject: str,
        html_body: str,
        text_body: str,
        reply_to: str | None = None,
    ) -> None:
        payload: dict[str, object] = {
            "From": f"{self.from_name} <{self.from_email}>",
            "To": to_email,
            "Subject": subject,
            "HtmlBody": html_body,
            "TextBody": text_body,
        }
        if reply_to:
            payload["ReplyTo"] = reply_to
        resp = httpx.post(
            "https://api.postmarkapp.com/email",
            headers={"X-Postmark-Server-Token": self.server_token},
            json=payload,
            timeout=15,
        )
        if resp.status_code >= 400:
            raise EmailDeliveryError(f"Postmark returned HTTP {resp.status_code}")


def get_email_provider() -> EmailProvider:
    settings = get_settings()
    provider = settings.email_provider
    if provider == "gmail_smtp":
        return SMTPProvider(
            host=settings.smtp_host or "smtp.gmail.com",
            port=settings.smtp_port or 587,
            username=settings.smtp_username or settings.email_from,
            password=settings.smtp_password,
            from_email=settings.email_from or settings.smtp_username,
            from_name=settings.email_from_name,
        )
    if provider in {"smtp", "ses"}:
        return SMTPProvider(
            host=settings.smtp_host,
            port=settings.smtp_port,
            username=settings.smtp_username,
            password=settings.smtp_password,
            from_email=settings.email_from,
            from_name=settings.email_from_name,
        )
    if provider == "resend":
        return ResendProvider(
            api_key=settings.resend_api_key,
            from_email=settings.email_from,
            from_name=settings.email_from_name,
        )
    if provider == "brevo":
        return BrevoProvider(
            api_key=settings.brevo_api_key,
            from_email=settings.email_from,
            from_name=settings.email_from_name,
        )
    if provider == "sendgrid":
        return SendGridProvider(
            api_key=settings.sendgrid_api_key,
            from_email=settings.email_from,
            from_name=settings.email_from_name,
        )
    if provider == "postmark":
        return PostmarkProvider(
            server_token=settings.postmark_server_token,
            from_email=settings.email_from,
            from_name=settings.email_from_name,
        )
    return DisabledEmailProvider()


def render_email_template(template_name: str, context: dict[str, str]) -> tuple[str, str, str]:
    safe = {k: html.escape(str(v)) for k, v in context.items()}
    app_name = safe.get("app_name", "Gym Management")
    name = safe.get("full_name", "Member")
    action_url = str(context.get("action_url", ""))
    safe_url = html.escape(action_url, quote=True)

    templates: dict[str, tuple[str, str, str]] = {
        "account_requested": (
            f"[{app_name}] New Account Request Pending Review",
            f"<h2>New Account Request</h2><p>A new {safe.get('requested_role', 'USER')} account request was submitted by <strong>{name}</strong> ({safe.get('requester_email', '')}).</p><p>Review and approve or reject this request inside the Super Admin portal:</p><p><a href=\"{safe_url}\">Open Super Admin Review Queue</a></p>",
            f"New {context.get('requested_role', 'USER')} account request from {context.get('full_name', '')} ({context.get('requester_email', '')}). Review in Super Admin portal: {action_url}",
        ),
        "account_approved": (
            f"[{app_name}] Your Account Has Been Approved",
            f"<h2>Account Approved</h2><p>Hi {name}, your account has been approved and is now active.</p><p>Set your password using the secure single-use link below:</p><p><a href=\"{safe_url}\">Set Your Password</a></p>",
            f"Hi {context.get('full_name', '')}, your account was approved. Set your password: {action_url}",
        ),
        "password_setup": (
            f"[{app_name}] Complete Your Password Setup",
            f"<h2>Set Your Password</h2><p>Hi {name}, click below to choose a password for your account. This single-use link expires in {safe.get('expiry_minutes', '30')} minutes.</p><p><a href=\"{safe_url}\">Set Password</a></p>",
            f"Hi {context.get('full_name', '')}, set your password using this single-use link (expires in {context.get('expiry_minutes', '30')} minutes): {action_url}",
        ),
        "password_reset": (
            f"[{app_name}] Password Reset Request",
            f"<h2>Password Reset</h2><p>Hi {name}, a password reset was requested for your account. Use the single-use link below (valid for {safe.get('expiry_minutes', '30')} minutes):</p><p><a href=\"{safe_url}\">Reset Password</a></p><p>If you did not request this, you can safely ignore this email.</p>",
            f"Hi {context.get('full_name', '')}, reset your password (expires in {context.get('expiry_minutes', '30')} minutes): {action_url}",
        ),
        "invitation": (
            f"[{app_name}] You Are Invited",
            f"<h2>Account Invitation</h2><p>Hi {name}, you have been invited as <strong>{safe.get('role', 'USER')}</strong> at {safe.get('gym_name', app_name)}.</p><p><a href=\"{safe_url}\">Accept Invitation &amp; Set Password</a></p>",
            f"Hi {context.get('full_name', '')}, you were invited as {context.get('role', 'USER')} at {context.get('gym_name', app_name)}. Accept & set password: {action_url}",
        ),
        "account_suspended": (
            f"[{app_name}] Account Suspended",
            f"<h2>Account Suspended</h2><p>Hi {name}, your account has been suspended and active sessions were revoked. Reason: {safe.get('reason', 'Administrative review')}.</p>",
            f"Hi {context.get('full_name', '')}, your account has been suspended and active sessions were revoked. Reason: {context.get('reason', 'Administrative review')}.",
        ),
        "account_deactivated": (
            f"[{app_name}] Account Deactivated",
            f"<h2>Account Deactivated</h2><p>Hi {name}, your account has been deactivated and all active sessions have been signed out.</p>",
            f"Hi {context.get('full_name', '')}, your account has been deactivated and active sessions were signed out.",
        ),
        "account_reactivated": (
            f"[{app_name}] Account Reactivated",
            f"<h2>Account Reactivated</h2><p>Hi {name}, your account is active again. You may sign in at <a href=\"{safe_url}\">{safe_url}</a>.</p>",
            f"Hi {context.get('full_name', '')}, your account is active again. Sign in: {action_url}",
        ),
        "email_verification": (
            f"[{app_name}] Verify Your Email Address",
            f"<h2>Email Verification</h2><p>Hi {name}, verify your email address using this single-use link:</p><p><a href=\"{safe_url}\">Verify Email</a></p>",
            f"Hi {context.get('full_name', '')}, verify your email address: {action_url}",
        ),
        "scanner_pairing": (
            f"[{app_name}] Pair Entrance Scanner ({safe.get('device_identifier', 'SCN')})",
            f"<h2>Pair Entrance Scanner</h2><p>A single-use pairing link was generated for scanner <strong>{safe.get('device_name', '')}</strong> (<code>{safe.get('device_identifier', '')}</code>) at <strong>{safe.get('gym_name', app_name)}</strong>.</p><p>Open this link on the entrance phone or kiosk browser within {safe.get('expiry_minutes', '15')} minutes to connect it:</p><p><a href=\"{safe_url}\">Open &amp; Pair Entrance Scanner</a></p><p style=\"word-break:break-all;font-size:12px;color:#aaa\">{safe_url}</p>",
            f"Open this link on the entrance phone or kiosk browser to pair {context.get('device_name', '')} ({context.get('device_identifier', '')}) at {context.get('gym_name', app_name)} (expires in {context.get('expiry_minutes', '15')} minutes): {action_url}",
        ),
    }
    if template_name not in templates:
        raise ValueError(f"Unknown email template: {template_name}")
    subject, body_html, body_text = templates[template_name]
    wrapped_html = (
        f"<div style=\"font-family:system-ui,sans-serif;max-width:560px;margin:0 auto;padding:24px;"
        f"background:#111;color:#f5f5f5;border-radius:12px;border:1px solid #332;\">{body_html}"
        f"<hr style=\"border:0;border-top:1px solid #332;margin:20px 0\"/><small style=\"color:#aaa\">{app_name}</small></div>"
    )
    return subject, wrapped_html, body_text


def resolve_reply_to(*, gym: Any = None, reply_to: str | None = None) -> str | None:
    if reply_to is not None:
        return reply_to.strip() or None
    if gym is not None:
        gym_email = (getattr(gym, "contact_email", "") or getattr(gym, "email", "") or "").strip()
        if gym_email:
            return gym_email
    settings = get_settings()
    return settings.email_reply_to.strip() or None


def send_templated_email(
    to_email: str,
    template_name: str,
    context: dict[str, str],
    *,
    gym: Any = None,
    reply_to: str | None = None,
) -> bool:
    subject, html_body, text_body = render_email_template(template_name, context)
    resolved_reply_to = resolve_reply_to(gym=gym, reply_to=reply_to)
    provider = get_email_provider()
    try:
        provider.send(
            to_email=to_email,
            subject=subject,
            html_body=html_body,
            text_body=text_body,
            reply_to=resolved_reply_to,
        )
        return True
    except Exception as exc:
        logger.error("Failed to send '%s' email to %s: %s", template_name, to_email, exc)
        return False
