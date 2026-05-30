import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean, Column, DateTime, Enum, ForeignKey,
    Integer, String, UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.core.database import Base


class UserRole(str, enum.Enum):
    USER = "USER"
    ADMIN = "ADMIN"
    ANALYST = "ANALYST"


class UserStatus(str, enum.Enum):
    ACTIVE = "ACTIVE"
    SUSPENDED = "SUSPENDED"
    LOCKED = "LOCKED"
    PENDING_VERIFICATION = "PENDING_VERIFICATION"


class VpaStatus(str, enum.Enum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    BLOCKED = "BLOCKED"


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("username", name="uk_users_username"),
        UniqueConstraint("email", name="uk_users_email"),
        UniqueConstraint("phone_number", name="uk_users_phone"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    username = Column(String(50), nullable=False)
    email = Column(String(150), nullable=False)
    password = Column(String, nullable=False)
    full_name = Column(String(100), nullable=False)
    phone_number = Column(String(15), nullable=True)
    role = Column(Enum(UserRole), nullable=False, default=UserRole.USER)
    status = Column(Enum(UserStatus), nullable=False, default=UserStatus.ACTIVE)
    device_id = Column(String, nullable=True)
    last_login = Column(DateTime, nullable=True)
    failed_login_attempts = Column(Integer, default=0)
    locked_until = Column(DateTime, nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)

    upi_vpas = relationship("UpiVpa", back_populates="user", cascade="all, delete-orphan")

    def is_account_locked(self) -> bool:
        if self.locked_until is None:
            return False
        return self.locked_until > datetime.utcnow()


class UpiVpa(Base):
    __tablename__ = "upi_vpas"
    __table_args__ = (
        UniqueConstraint("vpa", name="uk_upi_vpas_vpa"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    vpa = Column(String(100), nullable=False, unique=True)
    bank_name = Column(String(100), nullable=True)
    account_last4 = Column(String(4), nullable=True)
    status = Column(Enum(VpaStatus), nullable=False, default=VpaStatus.ACTIVE)
    is_primary = Column(Boolean, nullable=False, default=False)
    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", name="fk_upi_vpas_user"),
        nullable=False,
    )
    created_at = Column(DateTime, server_default=func.now(), nullable=False)

    user = relationship("User", back_populates="upi_vpas")
