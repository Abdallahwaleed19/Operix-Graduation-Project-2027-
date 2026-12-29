"""
app/schemas/auth.py
Pydantic schemas for human authentication endpoints (/api/v1/auth/*).
"""
from datetime import datetime
import re
from typing import Optional
import uuid

from pydantic import BaseModel, Field, field_validator


_EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_DATA_IMAGE_REGEX = re.compile(
    r"^data:image/(jpeg|jpg|png|webp);base64,[A-Za-z0-9+/=\s]+$"
)
_MAX_AVATAR_BYTES = 450_000


class ForgotPasswordRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=254)


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., min_length=16)
    new_password: str = Field(..., min_length=6, max_length=256)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=254, description="User email address.")
    password: str = Field(..., min_length=1, max_length=256, description="Plaintext password.")
    factory_id: Optional[uuid.UUID] = Field(
        default=None,
        description="Optional target factory UUID when user belongs to multiple factories.",
    )


class RefreshRequest(BaseModel):
    refresh_token: str = Field(..., min_length=16, description="Opaque refresh token.")
    factory_id: Optional[uuid.UUID] = Field(
        default=None,
        description="Optional target factory UUID when refreshing.",
    )


class LogoutRequest(BaseModel):
    refresh_token: str = Field(..., min_length=16, description="Refresh token to revoke.")


class AuthUserSummary(BaseModel):
    user_id: uuid.UUID
    email: str
    full_name: str
    role: str
    factory_id: uuid.UUID
    factory_name: str
    phone: Optional[str] = None
    contact_number: Optional[str] = None
    address: Optional[str] = None
    job_title: Optional[str] = None
    bio: Optional[str] = None
    avatar_url: Optional[str] = None


class LoginData(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: AuthUserSummary


class MeData(BaseModel):
    user_id: uuid.UUID
    factory_id: uuid.UUID
    role: str
    full_name: Optional[str] = None
    email: Optional[str] = None
    factory_name: Optional[str] = None
    phone: Optional[str] = None
    contact_number: Optional[str] = None
    address: Optional[str] = None
    job_title: Optional[str] = None
    bio: Optional[str] = None
    avatar_url: Optional[str] = None
    created_at: Optional[datetime] = None
    last_login_at: Optional[datetime] = None


class UpdateMeRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    email: Optional[str] = Field(default=None, min_length=3, max_length=254)
    phone: Optional[str] = Field(default=None, max_length=40)
    contact_number: Optional[str] = Field(default=None, max_length=40)
    address: Optional[str] = Field(default=None, max_length=300)
    job_title: Optional[str] = Field(default=None, max_length=100)
    bio: Optional[str] = Field(default=None, max_length=500)
    avatar_url: Optional[str] = Field(default=None, max_length=450_000)
    remove_avatar: bool = Field(default=False)

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip().lower()
        if not _EMAIL_REGEX.match(cleaned):
            raise ValueError("Please provide a valid email address.")
        return cleaned

    @field_validator("avatar_url")
    @classmethod
    def validate_avatar_url(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            return None
        if len(cleaned.encode("utf-8")) > _MAX_AVATAR_BYTES:
            raise ValueError("Avatar image exceeds the maximum allowed size (440 KB).")
        if cleaned.startswith("https://"):
            if len(cleaned) > 2048 or any(ch.isspace() for ch in cleaned):
                raise ValueError("Avatar URL must be a valid HTTPS URL.")
            return cleaned
        if _DATA_IMAGE_REGEX.match(cleaned):
            return cleaned
        raise ValueError(
            "Avatar must be a JPEG, PNG, or WebP image data URI or a valid HTTPS URL."
        )


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=256)
    new_password: str = Field(..., min_length=6, max_length=72)


class ChangePasswordData(BaseModel):
    message: str


class LogoutData(BaseModel):
    revoked: bool


class RegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=6, max_length=72)
    role_code: str = Field(default="safety_supervisor", max_length=40)
    factory_id: Optional[uuid.UUID] = Field(default=None)


class RegisterData(BaseModel):
    user_id: uuid.UUID
    email: str
    full_name: str
    role: str
    factory_name: str
    status: str
    admin_notified: bool
    message: str


class AcceptInviteRequest(BaseModel):
    token: str = Field(..., min_length=16, description="Single-use invitation token.")
    password: str = Field(..., min_length=6, max_length=72, description="New account password.")


class AcceptInviteData(BaseModel):
    user_id: uuid.UUID
    email: str
    full_name: str
    status: str
    message: str
