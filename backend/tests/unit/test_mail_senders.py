import logging
import smtplib
from typing import Any

import pytest

from app.core.config import Settings
from app.modules.mail.senders import (
    ConsoleSender,
    EmailSendError,
    OutgoingEmail,
    SmtpSender,
    build_mime,
    get_sender,
)

SECRET = "x" * 40
EMAIL = OutgoingEmail(
    to="lead@example.com", subject="Hello", body="Body text", reply_to="rep@acme.test"
)


def _settings(**overrides: Any) -> Settings:
    values: dict[str, Any] = {"jwt_secret": SECRET, "_env_file": None, **overrides}
    return Settings(**values)


def test_build_mime_sets_headers_and_body() -> None:
    message = build_mime(EMAIL, "Acme CRM <no-reply@acme.test>")
    assert message["From"] == "Acme CRM <no-reply@acme.test>"
    assert message["To"] == "lead@example.com"
    assert message["Reply-To"] == "rep@acme.test"
    assert message["Subject"] == "Hello"
    assert message["Message-ID"].endswith("@acme.test>")
    assert message.get_content().strip() == "Body text"


def test_get_sender_picks_backend() -> None:
    assert get_sender(_settings()).name == "console"
    assert get_sender(_settings(email_backend="smtp")).name == "smtp"


def test_console_sender_hides_bodies_in_production(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="app.mail")
    ConsoleSender(_settings()).send(EMAIL)
    ConsoleSender(_settings(environment="production")).send(EMAIL)
    local, production = (r.extra_fields for r in caplog.records)  # type: ignore[attr-defined]
    assert local["body"] == "Body text"
    assert "body" not in production


class FakeSMTP:
    instances: list["FakeSMTP"] = []
    fail_with: Exception | None = None

    def __init__(self, host: str, port: int, timeout: float, **kwargs: Any) -> None:
        self.host, self.port, self.kwargs = host, port, kwargs
        self.calls: list[str] = []
        self.sent: list[Any] = []
        FakeSMTP.instances.append(self)

    def __enter__(self) -> "FakeSMTP":
        return self

    def __exit__(self, *args: object) -> None:
        self.calls.append("quit")

    def starttls(self, context: object = None) -> None:
        self.calls.append("starttls")

    def login(self, user: str, password: str) -> None:
        self.calls.append(f"login:{user}:{password}")

    def send_message(self, message: Any) -> None:
        if FakeSMTP.fail_with is not None:
            raise FakeSMTP.fail_with
        self.sent.append(message)


@pytest.fixture
def fake_smtp(monkeypatch: pytest.MonkeyPatch) -> type[FakeSMTP]:
    FakeSMTP.instances = []
    FakeSMTP.fail_with = None
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(smtplib, "SMTP_SSL", FakeSMTP)
    return FakeSMTP


def test_smtp_sender_uses_starttls_and_login(fake_smtp: type[FakeSMTP]) -> None:
    settings = _settings(
        email_backend="smtp",
        smtp_host="smtp.example.com",
        smtp_port=587,
        smtp_username="mailer",
        smtp_password="pw",
    )
    SmtpSender(settings).send(EMAIL)
    (client,) = fake_smtp.instances
    assert (client.host, client.port) == ("smtp.example.com", 587)
    assert client.calls == ["starttls", "login:mailer:pw", "quit"]
    assert client.sent[0]["To"] == "lead@example.com"


def test_smtp_sender_without_tls_or_login(fake_smtp: type[FakeSMTP]) -> None:
    SmtpSender(_settings(smtp_security="none", smtp_host="mailpit", smtp_port=1025)).send(EMAIL)
    assert fake_smtp.instances[0].calls == ["quit"]


@pytest.mark.parametrize(
    ("error", "permanent"),
    [
        (smtplib.SMTPAuthenticationError(535, b"bad credentials"), True),
        (smtplib.SMTPRecipientsRefused({"lead@example.com": (550, b"no such user")}), True),
        (smtplib.SMTPDataError(550, b"rejected"), True),
        (smtplib.SMTPDataError(451, b"try again later"), False),
        (smtplib.SMTPServerDisconnected("connection lost"), False),
        (ConnectionRefusedError("refused"), False),
    ],
)
def test_smtp_errors_are_classified(
    fake_smtp: type[FakeSMTP], error: Exception, permanent: bool
) -> None:
    fake_smtp.fail_with = error
    with pytest.raises(EmailSendError) as caught:
        SmtpSender(_settings(email_backend="smtp")).send(EMAIL)
    assert caught.value.permanent is permanent
