"""FastAPI dependencies: database session, current user, and permission checks."""

import uuid
from collections.abc import Callable, Coroutine
from typing import Annotated, Any

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.exceptions import AuthenticationError, PermissionDeniedError
from app.core.permissions import Permission, has_permission
from app.core.security import decode_access_token
from app.modules.users.models import User

SessionDep = Annotated[AsyncSession, Depends(get_session)]

_bearer = HTTPBearer(auto_error=False)


async def get_current_user(
    session: SessionDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User:
    if credentials is None:
        raise AuthenticationError("Missing bearer token")
    claims = decode_access_token(credentials.credentials)
    try:
        user_id = uuid.UUID(claims["sub"])
    except ValueError as exc:
        raise AuthenticationError("Invalid access token") from exc
    # Re-read the user so deactivation and role changes take effect immediately,
    # not only when the 15-minute token expires.
    user = await session.get(User, user_id)
    if user is None or not user.is_active:
        raise AuthenticationError("User is inactive or no longer exists")
    changed = user.password_changed_at
    if changed is not None and int(claims["iat"]) < int(changed.timestamp()):
        raise AuthenticationError("Your password was changed; please sign in again")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_permission(
    permission: Permission,
) -> Callable[[User], Coroutine[Any, Any, User]]:
    async def _check(user: CurrentUser) -> User:
        if not has_permission(user.role, permission):
            raise PermissionDeniedError(f"Missing permission: {permission.value}")
        return user

    return _check
