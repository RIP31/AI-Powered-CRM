"""Email transports. Adding one means one class here and one branch in `get_sender`.

Senders are synchronous (stdlib smtplib) and run only in the Celery worker, never in a web
request, so a slow or unreachable mail server cannot slow down the API.
"""

import logging
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage as MimeMessage
from email.utils import formatdate, make_msgid, parseaddr
from typing import Protocol

from app.core.config import Settings, get_settings

logger = logging.getLogger("app.mail")


@dataclass(frozen=True)
class OutgoingEmail:
    to: str
    subject: str
    body: str
    reply_to: str | None = None
    sensitive: bool = False


class EmailSendError(Exception):
    """Delivery failed. `permanent` errors (bad address, auth refused) are not retried."""

    def __init__(self, message: str, *, permanent: bool = False) -> None:
        super().__init__(message)
        self.permanent = permanent


class EmailSender(Protocol):
    name: str

    def send(self, email: OutgoingEmail) -> None: ...


def build_mime(email: OutgoingEmail, sender: str) -> MimeMessage:
    message = MimeMessage()
    message["From"] = sender
    message["To"] = email.to
    if email.reply_to:
        message["Reply-To"] = email.reply_to
    message["Subject"] = email.subject
    message["Date"] = formatdate(localtime=False)
    domain = parseaddr(sender)[1].rpartition("@")[2] or "localhost"
    message["Message-ID"] = make_msgid(domain=domain)
    message.set_content(email.body)
    return message


class ConsoleSender:
    """Writes each email to the log instead of sending it. The default: needs no settings."""

    name = "console"

    def __init__(self, settings: Settings) -> None:
        # Bodies can hold password reset links: never write them to production logs.
        self.show_body = settings.environment != "production"

    def send(self, email: OutgoingEmail) -> None:
        fields: dict[str, object] = {"to": email.to, "subject": email.subject}
        if self.show_body:
            fields["body"] = email.body
        logger.info("email (console backend, not sent)", extra={"extra_fields": fields})


class SmtpSender:
    name = "smtp"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def _connect(self) -> smtplib.SMTP:
        s = self.settings
        if s.smtp_security == "ssl":
            return smtplib.SMTP_SSL(
                s.smtp_host,
                s.smtp_port,
                timeout=s.smtp_timeout_seconds,
                context=ssl.create_default_context(),
            )
        client = smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=s.smtp_timeout_seconds)
        if s.smtp_security == "starttls":
            client.starttls(context=ssl.create_default_context())
        return client

    def send(self, email: OutgoingEmail) -> None:
        s = self.settings
        message = build_mime(email, s.email_from)
        try:
            with self._connect() as client:
                if s.smtp_username:
                    password = s.smtp_password.get_secret_value() if s.smtp_password else ""
                    client.login(s.smtp_username, password)
                client.send_message(message)
        except smtplib.SMTPAuthenticationError as exc:
            raise EmailSendError(
                "SMTP server refused the username or password", permanent=True
            ) from exc
        except smtplib.SMTPRecipientsRefused as exc:
            raise EmailSendError("SMTP server refused the recipient", permanent=True) from exc
        except smtplib.SMTPResponseException as exc:
            # 5xx replies are permanent ("no such mailbox"); 4xx are worth retrying.
            raw = exc.smtp_error
            detail = raw.decode(errors="replace") if isinstance(raw, bytes) else str(raw)
            raise EmailSendError(
                f"SMTP error {exc.smtp_code}: {detail}"[:300], permanent=exc.smtp_code >= 500
            ) from exc
        except (smtplib.SMTPException, OSError) as exc:
            raise EmailSendError(f"Could not reach the SMTP server: {exc}"[:300]) from exc


def get_sender(settings: Settings | None = None) -> EmailSender:
    settings = settings or get_settings()
    if settings.email_backend == "smtp":
        return SmtpSender(settings)
    return ConsoleSender(settings)
