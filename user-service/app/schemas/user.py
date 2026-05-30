import re
from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.models.user import UserRole, UserStatus, VpaStatus


# ── Request schemas ───────────────────────────────────────────────────────────

class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    email: EmailStr
    password: str = Field(..., min_length=6, max_length=100)
    full_name: str = Field(..., min_length=1, max_length=100)
    phone_number: Optional[str] = Field(None, max_length=15)
    device_id: Optional[str] = None


class LoginRequest(BaseModel):
    username_or_email: str = Field(..., alias="usernameOrEmail")
    password: str
    device_id: Optional[str] = Field(None, alias="deviceId")

    model_config = {"populate_by_name": True}


class UpdateUserRequest(BaseModel):
    full_name: Optional[str] = Field(None, max_length=100, alias="fullName")
    phone_number: Optional[str] = Field(None, max_length=15, alias="phoneNumber")
    device_id: Optional[str] = Field(None, alias="deviceId")

    model_config = {"populate_by_name": True}


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., alias="currentPassword")
    new_password: str = Field(..., min_length=6, alias="newPassword")

    model_config = {"populate_by_name": True}


class VpaRequest(BaseModel):
    vpa: str = Field(..., max_length=100)
    bank_name: Optional[str] = Field(None, max_length=100, alias="bankName")
    account_last4: Optional[str] = Field(None, max_length=4, alias="accountLast4")
    is_primary: bool = Field(False, alias="isPrimary")

    model_config = {"populate_by_name": True}

    @field_validator("vpa")
    @classmethod
    def validate_vpa_format(cls, v: str) -> str:
        if not re.match(r"^[a-zA-Z0-9._-]+@[a-zA-Z]+$", v):
            raise ValueError("Invalid VPA format")
        return v


class ChangeStatusRequest(BaseModel):
    status: str


# ── Response schemas ──────────────────────────────────────────────────────────

class UserResponse(BaseModel):
    id: UUID
    username: str
    email: str
    full_name: str
    phone_number: Optional[str]
    role: UserRole
    status: UserStatus
    device_id: Optional[str]
    last_login: Optional[datetime]
    created_at: datetime

    model_config = {"from_attributes": True}


class VpaResponse(BaseModel):
    id: UUID
    vpa: str
    bank_name: Optional[str]
    account_last4: Optional[str]
    status: VpaStatus
    is_primary: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class AuthResponse(BaseModel):
    token: str
    token_type: str = "Bearer"
    expires_in: int
    user: UserResponse
