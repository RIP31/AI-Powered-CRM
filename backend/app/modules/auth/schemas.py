from pydantic import BaseModel, EmailStr, Field, field_validator

PASSWORD_FIELD = Field(min_length=12, max_length=128)


class RegisterRequest(BaseModel):
    """Self-service signup creates a new organization with the caller as its Admin."""

    organization_name: str = Field(min_length=1, max_length=200)
    full_name: str = Field(min_length=1, max_length=200)
    email: EmailStr
    password: str = PASSWORD_FIELD

    @field_validator("email")
    @classmethod
    def _lower(cls, v: str) -> str:
        return v.lower()


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def _lower(cls, v: str) -> str:
        return v.lower()


class AcceptInvitationRequest(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    full_name: str = Field(min_length=1, max_length=200)
    password: str = PASSWORD_FIELD


class ForgotPasswordRequest(BaseModel):
    email: EmailStr

    @field_validator("email")
    @classmethod
    def _lower(cls, v: str) -> str:
        return v.lower()


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    password: str = PASSWORD_FIELD


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = PASSWORD_FIELD


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"  # noqa: S105 - OAuth2 token type, not a secret
    expires_in: int
