"""Registration, login, refresh-token rotation, logout, invitations and passwords."""

import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from urllib.parse import quote

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import AppError, AuthenticationError, ConflictError
from app.core.permissions import Role
from app.core.security import (
    create_access_token,
    generate_opaque_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.modules.audit import service as audit
from app.modules.auth.models import Invitation, PasswordResetToken, RefreshToken
from app.modules.auth.schemas import (
    AcceptInvitationRequest,
    ChangePasswordRequest,
    RegisterRequest,
    ResetPasswordRequest,
)
from app.modules.deals.service import add_default_pipeline
from app.modules.mail import service as mail
from app.modules.mail import templates
from app.modules.organizations.models import Organization
from app.modules.users.models import User

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class IssuedTokens:
    access_token: str
    refresh_token: str
    expires_in: int


async def get_user_by_email(session: AsyncSession, email: str) -> User | None:
    result = await session.scalars(select(User).where(func.lower(User.email) == email.lower()))
    return result.first()


async def _issue_tokens(
    session: AsyncSession, user: User, family_id: uuid.UUID | None = None
) -> IssuedTokens:
    settings = get_settings()
    raw_refresh = generate_opaque_token()
    session.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_token(raw_refresh),
            family_id=family_id or uuid.uuid4(),
            expires_at=datetime.now(UTC) + timedelta(days=settings.refresh_token_ttl_days),
        )
    )
    access = create_access_token(
        user_id=user.id, organization_id=user.organization_id, role=user.role.value
    )
    return IssuedTokens(access, raw_refresh, settings.access_token_ttl_minutes * 60)


async def register(
    session: AsyncSession, data: RegisterRequest, ip: str | None = None
) -> IssuedTokens:
    if await get_user_by_email(session, data.email):
        raise ConflictError("An account with this email already exists")
    org = Organization(name=data.organization_name)
    session.add(org)
    await session.flush()
    user = User(
        organization_id=org.id,
        email=data.email,
        full_name=data.full_name,
        password_hash=hash_password(data.password),
        role=Role.ADMIN,
    )
    session.add(user)
    add_default_pipeline(session, org.id)
    await session.flush()
    audit.record(
        session,
        organization_id=org.id,
        actor_id=user.id,
        action="organization.created",
        entity_type="organization",
        entity_id=org.id,
        after={"name": org.name},
        ip_address=ip,
    )
    tokens = await _issue_tokens(session, user)
    await session.commit()
    return tokens


async def login(
    session: AsyncSession, email: str, password: str, ip: str | None = None
) -> IssuedTokens:
    user = await get_user_by_email(session, email)
    valid = verify_password(password, user.password_hash if user else None)
    if user is None or not valid or not user.is_active:
        # Same message for every failure so the response does not reveal which emails exist.
        raise AuthenticationError("Incorrect email or password")
    user.last_login_at = datetime.now(UTC)
    audit.record(
        session,
        organization_id=user.organization_id,
        actor_id=user.id,
        action="auth.login",
        entity_type="user",
        entity_id=user.id,
        ip_address=ip,
    )
    tokens = await _issue_tokens(session, user)
    await session.commit()
    return tokens


async def _revoke_family(session: AsyncSession, family_id: uuid.UUID) -> None:
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )


async def refresh(session: AsyncSession, raw_token: str | None) -> IssuedTokens:
    if not raw_token:
        raise AuthenticationError("Missing refresh token")
    # Row lock: two concurrent refreshes with the same token cannot both succeed.
    token = (
        await session.scalars(
            select(RefreshToken)
            .where(RefreshToken.token_hash == hash_token(raw_token))
            .with_for_update()
        )
    ).first()
    if token is None:
        raise AuthenticationError("Invalid refresh token")
    now = datetime.now(UTC)
    if token.revoked_at is not None:
        # A rotated token was replayed: assume it was stolen and end every session from it.
        await _revoke_family(session, token.family_id)
        await session.commit()
        raise AuthenticationError("Refresh token reuse detected; please sign in again")
    if token.expires_at <= now:
        raise AuthenticationError("Refresh token expired")
    user = await session.get(User, token.user_id)
    if user is None or not user.is_active:
        raise AuthenticationError("User is inactive or no longer exists")
    token.revoked_at = now
    tokens = await _issue_tokens(session, user, family_id=token.family_id)
    await session.commit()
    return tokens


async def logout(session: AsyncSession, raw_token: str | None) -> None:
    if not raw_token:
        return
    token = (
        await session.scalars(
            select(RefreshToken).where(RefreshToken.token_hash == hash_token(raw_token))
        )
    ).first()
    if token is not None:
        await _revoke_family(session, token.family_id)
        await session.commit()


async def accept_invitation(
    session: AsyncSession, data: AcceptInvitationRequest, ip: str | None = None
) -> IssuedTokens:
    invitation = (
        await session.scalars(
            select(Invitation)
            .where(Invitation.token_hash == hash_token(data.token))
            .with_for_update()
        )
    ).first()
    now = datetime.now(UTC)
    if invitation is None or invitation.accepted_at is not None or invitation.expires_at <= now:
        raise AuthenticationError("Invitation is invalid or has expired")
    if await get_user_by_email(session, invitation.email):
        raise ConflictError("An account with this email already exists")
    user = User(
        organization_id=invitation.organization_id,
        email=invitation.email,
        full_name=data.full_name,
        password_hash=hash_password(data.password),
        role=invitation.role,
        team_id=invitation.team_id,
    )
    session.add(user)
    invitation.accepted_at = now
    await session.flush()
    audit.record(
        session,
        organization_id=user.organization_id,
        actor_id=user.id,
        action="invitation.accepted",
        entity_type="user",
        entity_id=user.id,
        after={"email": user.email, "role": user.role.value},
        ip_address=ip,
    )
    tokens = await _issue_tokens(session, user)
    await session.commit()
    return tokens


async def _revoke_all_sessions(session: AsyncSession, user_id: uuid.UUID) -> None:
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )


def _set_password(session: AsyncSession, user: User, password: str, how: str) -> None:
    """New hash, end every session, and tell the owner of the address."""
    now = datetime.now(UTC)
    user.password_hash = hash_password(password)
    user.password_changed_at = now
    subject, body = templates.password_changed(user.full_name, now, how)
    mail.queue_email(
        session,
        organization_id=user.organization_id,
        to=user.email,
        subject=subject,
        body=body,
        kind="password_changed",
    )


async def request_password_reset(session: AsyncSession, email: str, ip: str | None) -> None:
    """Email a reset link if the address belongs to an active user. Silent otherwise, so the
    response never reveals which emails have accounts."""
    user = await get_user_by_email(session, email)
    if user is None or not user.is_active:
        logger.info("password reset requested for unknown or inactive email")
        return
    settings = get_settings()
    now = datetime.now(UTC)
    # Only the newest link works.
    await session.execute(
        update(PasswordResetToken)
        .where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))
        .values(used_at=now)
    )
    raw = generate_opaque_token()
    session.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=hash_token(raw),
            expires_at=now + timedelta(minutes=settings.password_reset_ttl_minutes),
        )
    )
    url = templates.link(f"/reset-password?token={quote(raw)}")
    subject, body = templates.password_reset(
        user.full_name, url, settings.password_reset_ttl_minutes
    )
    mail.queue_email(
        session,
        organization_id=user.organization_id,
        to=user.email,
        subject=subject,
        body=body,
        kind="password_reset",
        sensitive=True,
    )
    audit.record(
        session,
        organization_id=user.organization_id,
        actor_id=None,
        action="auth.password_reset_requested",
        entity_type="user",
        entity_id=user.id,
        ip_address=ip,
    )
    await session.commit()
    mail.request_delivery()


async def reset_password(
    session: AsyncSession, data: ResetPasswordRequest, ip: str | None = None
) -> None:
    token = (
        await session.scalars(
            select(PasswordResetToken)
            .where(PasswordResetToken.token_hash == hash_token(data.token))
            .with_for_update()
        )
    ).first()
    now = datetime.now(UTC)
    if token is None or token.used_at is not None or token.expires_at <= now:
        raise AuthenticationError("This reset link is invalid or has expired")
    user = await session.get(User, token.user_id)
    if user is None or not user.is_active:
        raise AuthenticationError("This reset link is invalid or has expired")
    token.used_at = now
    _set_password(session, user, data.password, "reset")
    await _revoke_all_sessions(session, user.id)
    audit.record(
        session,
        organization_id=user.organization_id,
        actor_id=user.id,
        action="auth.password_reset",
        entity_type="user",
        entity_id=user.id,
        ip_address=ip,
    )
    await session.commit()
    mail.request_delivery()


async def change_password(
    session: AsyncSession, user: User, data: ChangePasswordRequest, ip: str | None = None
) -> IssuedTokens:
    """Change your own password. Every session ends; this one gets fresh tokens."""
    if not verify_password(data.current_password, user.password_hash):
        raise AppError("Your current password is incorrect")
    if data.new_password == data.current_password:
        raise AppError("Choose a password that is different from your current one")
    _set_password(session, user, data.new_password, "changed")
    await _revoke_all_sessions(session, user.id)
    audit.record(
        session,
        organization_id=user.organization_id,
        actor_id=user.id,
        action="auth.password_changed",
        entity_type="user",
        entity_id=user.id,
        ip_address=ip,
    )
    await session.flush()
    tokens = await _issue_tokens(session, user)
    await session.commit()
    mail.request_delivery()
    return tokens
