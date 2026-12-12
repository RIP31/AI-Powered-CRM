"""Import every model module so Alembic and SQLAlchemy see the full metadata."""

from app.modules.accounts.models import Account
from app.modules.activities.models import Activity
from app.modules.audit.models import AuditLog
from app.modules.auth.models import Invitation, PasswordResetToken, RefreshToken
from app.modules.contacts.models import Contact
from app.modules.deals.models import Deal, DealStageHistory, Pipeline, Stage
from app.modules.leads.models import Lead
from app.modules.mail.models import EmailMessage
from app.modules.notifications.models import Notification
from app.modules.organizations.models import Organization
from app.modules.tasks.models import Task
from app.modules.teams.models import Team
from app.modules.users.models import User
from app.shared.models import Base

__all__ = [
    "Account",
    "Activity",
    "AuditLog",
    "Base",
    "Contact",
    "Deal",
    "DealStageHistory",
    "EmailMessage",
    "Invitation",
    "Lead",
    "Notification",
    "Organization",
    "PasswordResetToken",
    "Pipeline",
    "RefreshToken",
    "Stage",
    "Task",
    "Team",
    "User",
]
