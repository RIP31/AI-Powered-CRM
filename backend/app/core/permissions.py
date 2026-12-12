"""Roles, permissions and row-level visibility scoping.

Permissions are defined in code (not in tables): the three roles are fixed, and a
permission editor would be overengineering for this stage. See docs/architecture.md.
"""

import enum
import uuid
from typing import TYPE_CHECKING

from sqlalchemy import ColumnElement, select, true
from sqlalchemy.orm import InstrumentedAttribute

if TYPE_CHECKING:
    from app.modules.users.models import User


class Role(enum.StrEnum):
    ADMIN = "admin"
    MANAGER = "manager"
    SALES_REP = "sales_rep"


class Permission(enum.StrEnum):
    USERS_READ = "users:read"
    USERS_INVITE = "users:invite"
    USERS_MANAGE = "users:manage"
    TEAMS_READ = "teams:read"
    TEAMS_MANAGE = "teams:manage"
    AUDIT_READ = "audit:read"
    RECORDS_DELETE = "records:delete"
    RECORDS_REASSIGN = "records:reassign"
    PIPELINES_MANAGE = "pipelines:manage"
    DATA_IMPORT = "data:import"
    SCORING_MANAGE = "scoring:manage"
    REPORTS_TEAM = "reports:team"
    EMAIL_MANAGE = "email:manage"


ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.ADMIN: frozenset(Permission),
    Role.MANAGER: frozenset(
        {
            Permission.USERS_READ,
            Permission.TEAMS_READ,
            Permission.RECORDS_DELETE,
            Permission.RECORDS_REASSIGN,
            Permission.DATA_IMPORT,
            Permission.REPORTS_TEAM,
        }
    ),
    Role.SALES_REP: frozenset({Permission.USERS_READ, Permission.TEAMS_READ}),
}


def has_permission(role: Role, permission: Permission) -> bool:
    return permission in ROLE_PERMISSIONS[role]


def owner_scope(
    user: "User", owner_column: InstrumentedAttribute[uuid.UUID]
) -> ColumnElement[bool]:
    """SQL filter limiting rows to those the user may see, based on who owns them.

    - Admin: everything in the organization (the organization filter is applied separately).
    - Manager: rows owned by anyone on their team, plus their own.
    - Sales rep: only rows they own.

    Every list/detail query on owned records must combine this with an organization filter,
    so scoping is enforced in the query layer rather than only by route decorators.
    """
    from app.modules.users.models import User as UserModel

    if user.role is Role.ADMIN:
        return true()
    if user.role is Role.MANAGER and user.team_id is not None:
        team_members = select(UserModel.id).where(
            UserModel.team_id == user.team_id,
            UserModel.organization_id == user.organization_id,
        )
        return owner_column.in_(team_members) | (owner_column == user.id)
    return owner_column == user.id
