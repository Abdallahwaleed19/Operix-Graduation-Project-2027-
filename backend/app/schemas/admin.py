"""
app/schemas/admin.py
Pydantic schemas for S-4 Users, Roles/Permissions, and Factory Settings APIs.
Explicitly excludes password hashes, token hashes, and private auth metadata.
"""
from datetime import datetime
from typing import List, Optional
import uuid

from pydantic import BaseModel, ConfigDict, Field

from ..models.enums import FactoryStatus, NotificationChannel, SeverityLevel, UserStatus


class FactoryUserResponse(BaseModel):
    user_id: uuid.UUID
    factory_id: uuid.UUID
    email: str
    full_name: str
    phone: Optional[str] = None
    contact_number: Optional[str] = None
    address: Optional[str] = None
    job_title: Optional[str] = None
    avatar_url: Optional[str] = None
    status: UserStatus
    role_id: uuid.UUID
    role_code: str
    role_name: str
    membership_active: bool
    activated_at: Optional[datetime] = None
    created_at: datetime


class FactoryUserListResponse(BaseModel):
    items: List[FactoryUserResponse]
    total: int


class UserInviteRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=254)
    full_name: str = Field(..., min_length=1, max_length=120)
    role_code: str = Field(..., min_length=1, max_length=40)


class UserUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    status: Optional[UserStatus] = None
    membership_active: Optional[bool] = None
    role_code: Optional[str] = Field(default=None, min_length=1, max_length=40)


class MembershipRoleAssignRequest(BaseModel):
    role_code: str = Field(..., min_length=1, max_length=40)


class PermissionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    description: str


class RoleResponse(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    permissions: List[PermissionResponse] = []


class RoleListResponse(BaseModel):
    items: List[RoleResponse]
    total: int


class FactorySettingsResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    status: FactoryStatus
    timezone: str
    evidence_retention_days: int
    created_at: datetime
    updated_at: datetime


class FactorySettingsUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    timezone: Optional[str] = Field(default=None, min_length=1, max_length=40)
    evidence_retention_days: Optional[int] = Field(default=None, ge=1)


class NotificationTargetCreate(BaseModel):
    label: str = Field(..., min_length=1, max_length=100)
    channel: NotificationChannel
    address: str = Field(..., min_length=1, max_length=255)
    min_severity: SeverityLevel = SeverityLevel.HIGH
    is_enabled: bool = True


class NotificationTargetUpdate(BaseModel):
    label: Optional[str] = Field(default=None, min_length=1, max_length=100)
    channel: Optional[NotificationChannel] = None
    address: Optional[str] = Field(default=None, min_length=1, max_length=255)
    min_severity: Optional[SeverityLevel] = None
    is_enabled: Optional[bool] = None


class NotificationTargetResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    factory_id: uuid.UUID
    label: str
    channel: NotificationChannel
    address: str
    min_severity: SeverityLevel
    is_enabled: bool
    created_at: datetime


class NotificationTargetListResponse(BaseModel):
    items: List[NotificationTargetResponse]
    total: int
