"""Plain-text emails the app sends. Each function returns (subject, body)."""

from datetime import datetime

from app.core.config import get_settings


def link(path: str) -> str:
    return get_settings().app_base_url.rstrip("/") + path


def password_reset(full_name: str, url: str, ttl_minutes: int) -> tuple[str, str]:
    app = get_settings().app_name
    return (
        f"Reset your {app} password",
        f"Hi {full_name},\n\n"
        f"Someone asked to reset the password for your {app} account. To choose a new "
        f"password, open this link within {ttl_minutes} minutes:\n\n{url}\n\n"
        "The link works once. If you didn't ask for this, ignore this email: your password "
        "stays the same.\n",
    )


def password_changed(full_name: str, when: datetime, how: str) -> tuple[str, str]:
    app = get_settings().app_name
    return (
        f"Your {app} password was changed",
        f"Hi {full_name},\n\n"
        f"The password for your {app} account was {how} on {when:%Y-%m-%d at %H:%M} UTC, "
        "and every other signed-in session was signed out.\n\n"
        "If this wasn't you, reset your password now and tell your administrator:\n\n"
        f"{link('/forgot-password')}\n",
    )


def invitation(
    inviter: str, organization: str, role: str, url: str, expires_at: datetime
) -> tuple[str, str]:
    app = get_settings().app_name
    return (
        f"{inviter} invited you to {organization} on {app}",
        f"Hi,\n\n{inviter} invited you to join {organization} on {app} as {role}.\n\n"
        f"To accept, open this link and choose a password:\n\n{url}\n\n"
        f"The link works once and expires on {expires_at:%Y-%m-%d at %H:%M} UTC.\n",
    )


def task_reminder(full_name: str, title: str, due: datetime | None) -> tuple[str, str]:
    due_line = f"It's due {due:%Y-%m-%d at %H:%M} UTC.\n\n" if due else ""
    return (
        f"Reminder: {title}",
        f'Hi {full_name},\n\nThis is your reminder for the task "{title}".\n'
        f"{due_line}Open your tasks: {link('/tasks')}\n\n"
        f"You can turn off reminder emails in Settings: {link('/settings')}\n",
    )
