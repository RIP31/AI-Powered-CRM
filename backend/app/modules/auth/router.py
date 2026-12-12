from typing import Annotated

from fastapi import APIRouter, Cookie, Request, Response, status

from app.core import rate_limit
from app.core.config import get_settings
from app.core.deps import CurrentUser, SessionDep
from app.modules.auth import service
from app.modules.auth.schemas import (
    AcceptInvitationRequest,
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    RegisterRequest,
    ResetPasswordRequest,
    TokenResponse,
)
from app.modules.users.schemas import UserOut

router = APIRouter(prefix="/auth", tags=["auth"])

settings = get_settings()
RefreshCookie = Annotated[str | None, Cookie(alias=settings.refresh_cookie_name)]


def _client_ip(request: Request) -> str | None:
    # Behind the proxy this is the real client, because uvicorn runs with --proxy-headers.
    return request.client.host if request.client else None


async def _throttle(key: str, limit: int, window_seconds: int) -> None:
    if settings.auth_rate_limit_enabled:
        minutes = max(1, window_seconds // 60)
        await rate_limit.enforce(
            key,
            limit,
            window_seconds,
            f"Too many attempts. Please wait up to {minutes} minutes and try again.",
        )


def _respond(response: Response, tokens: service.IssuedTokens) -> TokenResponse:
    # The refresh token never reaches JavaScript: httpOnly cookie, scoped to the auth routes.
    response.set_cookie(
        key=settings.refresh_cookie_name,
        value=tokens.refresh_token,
        max_age=settings.refresh_token_ttl_days * 86400,
        httponly=True,
        secure=settings.refresh_cookie_secure,
        samesite="strict",
        path=f"{settings.api_prefix}/auth",
    )
    return TokenResponse(access_token=tokens.access_token, expires_in=tokens.expires_in)


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(
    data: RegisterRequest, request: Request, response: Response, session: SessionDep
) -> TokenResponse:
    """Create a new organization with the caller as its Admin."""
    await _throttle(f"signup:ip:{_client_ip(request)}", settings.signups_per_ip_per_hour, 3600)
    return _respond(response, await service.register(session, data, _client_ip(request)))


@router.post("/login", response_model=TokenResponse)
async def login(
    data: LoginRequest, request: Request, response: Response, session: SessionDep
) -> TokenResponse:
    """Rate limited per client IP and per email address, to slow down password guessing."""
    window = settings.login_window_seconds
    await _throttle(f"login:ip:{_client_ip(request)}", settings.login_attempts_per_ip, window)
    await _throttle(
        f"login:email:{rate_limit.fingerprint(data.email)}",
        settings.login_attempts_per_email,
        window,
    )
    tokens = await service.login(session, data.email, data.password, _client_ip(request))
    return _respond(response, tokens)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    response: Response, session: SessionDep, refresh_token: RefreshCookie = None
) -> TokenResponse:
    """Exchange the refresh cookie for a new access token. The refresh token is rotated."""
    return _respond(response, await service.refresh(session, refresh_token))


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    response: Response, session: SessionDep, refresh_token: RefreshCookie = None
) -> None:
    await service.logout(session, refresh_token)
    response.delete_cookie(settings.refresh_cookie_name, path=f"{settings.api_prefix}/auth")


@router.post(
    "/accept-invitation", response_model=TokenResponse, status_code=status.HTTP_201_CREATED
)
async def accept_invitation(
    data: AcceptInvitationRequest, request: Request, response: Response, session: SessionDep
) -> TokenResponse:
    await _throttle(f"invite:ip:{_client_ip(request)}", settings.signups_per_ip_per_hour, 3600)
    tokens = await service.accept_invitation(session, data, _client_ip(request))
    return _respond(response, tokens)


@router.post("/forgot-password", status_code=status.HTTP_202_ACCEPTED)
async def forgot_password(
    data: ForgotPasswordRequest, request: Request, session: SessionDep
) -> dict[str, str]:
    """Email a single-use reset link. Same answer whether or not the email has an account."""
    ip = _client_ip(request)
    await _throttle(f"reset:ip:{ip}", settings.password_resets_per_ip_per_hour, 3600)
    await _throttle(
        f"reset:email:{rate_limit.fingerprint(data.email)}",
        settings.password_resets_per_email_per_hour,
        3600,
    )
    await service.request_password_reset(session, data.email, ip)
    return {"detail": "If an account uses this email, a reset link is on its way."}


@router.post("/reset-password", status_code=status.HTTP_204_NO_CONTENT)
async def reset_password(data: ResetPasswordRequest, request: Request, session: SessionDep) -> None:
    """Set a new password with a reset link. Signs the user out everywhere."""
    ip = _client_ip(request)
    await _throttle(f"reset:ip:{ip}", settings.password_resets_per_ip_per_hour, 3600)
    await service.reset_password(session, data, ip)


@router.post("/change-password", response_model=TokenResponse)
async def change_password(
    data: ChangePasswordRequest,
    user: CurrentUser,
    request: Request,
    response: Response,
    session: SessionDep,
) -> TokenResponse:
    """Change your own password. Other sessions are signed out; this one gets new tokens."""
    await _throttle(
        f"password:user:{user.id}", settings.login_attempts_per_email, settings.login_window_seconds
    )
    tokens = await service.change_password(session, user, data, _client_ip(request))
    return _respond(response, tokens)


@router.get("/me", response_model=UserOut)
async def me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)
