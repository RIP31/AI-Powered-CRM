from typing import Annotated

from fastapi import APIRouter, Cookie, Request, Response, status

from app.core.config import get_settings
from app.core.deps import CurrentUser, SessionDep
from app.modules.auth import service
from app.modules.auth.schemas import (
    AcceptInvitationRequest,
    LoginRequest,
    RegisterRequest,
    TokenResponse,
)
from app.modules.users.schemas import UserOut

router = APIRouter(prefix="/auth", tags=["auth"])

settings = get_settings()
RefreshCookie = Annotated[str | None, Cookie(alias=settings.refresh_cookie_name)]


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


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
    return _respond(response, await service.register(session, data, _client_ip(request)))


@router.post("/login", response_model=TokenResponse)
async def login(
    data: LoginRequest, request: Request, response: Response, session: SessionDep
) -> TokenResponse:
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
    tokens = await service.accept_invitation(session, data, _client_ip(request))
    return _respond(response, tokens)


@router.get("/me", response_model=UserOut)
async def me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)
