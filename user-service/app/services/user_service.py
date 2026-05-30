import logging
from datetime import datetime, timedelta
from typing import List, Optional
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import create_access_token, hash_password, verify_password
from app.kafka import user_events
from app.models.user import UpiVpa, User, UserRole, UserStatus, VpaStatus
from app.schemas.user import (
    AuthResponse,
    ChangePasswordRequest,
    LoginRequest,
    RegisterRequest,
    UpdateUserRequest,
    UserResponse,
    VpaRequest,
    VpaResponse,
)

logger = logging.getLogger(__name__)

MAX_FAILED_ATTEMPTS = 5
LOCK_DURATION_MINUTES = 30


# ── AUTH ──────────────────────────────────────────────────────────────────────

def register(db: Session, req: RegisterRequest) -> AuthResponse:
    if db.query(User).filter(User.username == req.username).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Username already taken: {req.username}",
        )
    if db.query(User).filter(User.email == req.email).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Email already registered: {req.email}",
        )
    if req.phone_number:
        if db.query(User).filter(User.phone_number == req.phone_number).first():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Phone number already registered",
            )

    user = User(
        username=req.username,
        email=req.email,
        password=hash_password(req.password),
        full_name=req.full_name,
        phone_number=req.phone_number,
        device_id=req.device_id,
        role=UserRole.USER,
        status=UserStatus.ACTIVE,
        failed_login_attempts=0,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    logger.info("New user registered: id=%s username=%s", user.id, user.username)
    user_events.publish_user_registered(user)
    return _build_auth_response(user)


def login(db: Session, req: LoginRequest) -> AuthResponse:
    user = db.query(User).filter(
        (User.username == req.username_or_email) | (User.email == req.username_or_email)
    ).first()

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
        )

    if user.is_account_locked():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Account locked until {user.locked_until}. Too many failed attempts.",
        )

    if not verify_password(req.password, user.password):
        _handle_failed_login(db, user)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
        )

    # Successful — reset counters
    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_login = datetime.utcnow()
    if req.device_id:
        user.device_id = req.device_id
    db.commit()
    db.refresh(user)

    logger.info("User logged in: %s", user.username)
    user_events.publish_user_logged_in(user)
    return _build_auth_response(user)


def _handle_failed_login(db: Session, user: User):
    user.failed_login_attempts = (user.failed_login_attempts or 0) + 1
    if user.failed_login_attempts >= MAX_FAILED_ATTEMPTS:
        user.locked_until = datetime.utcnow() + timedelta(minutes=LOCK_DURATION_MINUTES)
        user.status = UserStatus.LOCKED
        logger.warning(
            "User locked after %d failed attempts: %s",
            user.failed_login_attempts,
            user.username,
        )
        db.commit()
        user_events.publish_user_locked(user)
    else:
        db.commit()


def _build_auth_response(user: User) -> AuthResponse:
    token = create_access_token(user.username, user.role.value)
    return AuthResponse(
        token=token,
        expires_in=settings.JWT_EXPIRATION_MS,
        user=UserResponse.model_validate(user),
    )


# ── USER PROFILE ──────────────────────────────────────────────────────────────

def get_user_by_id(db: Session, user_id: UUID) -> UserResponse:
    return UserResponse.model_validate(_find_user_by_id(db, user_id))


def get_user_by_username(db: Session, username: str) -> UserResponse:
    user = db.query(User).filter(User.username == username).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User not found: {username}",
        )
    return UserResponse.model_validate(user)


def update_user(db: Session, user_id: UUID, req: UpdateUserRequest) -> UserResponse:
    user = _find_user_by_id(db, user_id)

    if req.full_name:
        user.full_name = req.full_name
    if req.phone_number:
        existing = db.query(User).filter(
            User.phone_number == req.phone_number,
            User.id != user_id,
        ).first()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Phone number already in use",
            )
        user.phone_number = req.phone_number
    if req.device_id:
        user.device_id = req.device_id

    db.commit()
    db.refresh(user)
    logger.info("User updated: %s", user.username)
    user_events.publish_user_updated(user)
    return UserResponse.model_validate(user)


def change_password(db: Session, user_id: UUID, req: ChangePasswordRequest):
    user = _find_user_by_id(db, user_id)
    if not verify_password(req.current_password, user.password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect",
        )
    user.password = hash_password(req.new_password)
    db.commit()
    logger.info("Password changed for user: %s", user.username)
    user_events.publish_password_changed(user)


# ── VPA MANAGEMENT ────────────────────────────────────────────────────────────

def add_vpa(db: Session, user_id: UUID, req: VpaRequest) -> VpaResponse:
    user = _find_user_by_id(db, user_id)

    if db.query(UpiVpa).filter(UpiVpa.vpa == req.vpa).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"VPA already registered: {req.vpa}",
        )

    if req.is_primary:
        existing_primary = db.query(UpiVpa).filter(
            UpiVpa.user_id == user_id,
            UpiVpa.is_primary == True,  # noqa: E712
        ).first()
        if existing_primary:
            existing_primary.is_primary = False
            db.commit()

    vpa = UpiVpa(
        vpa=req.vpa,
        bank_name=req.bank_name,
        account_last4=req.account_last4,
        is_primary=req.is_primary,
        status=VpaStatus.ACTIVE,
        user_id=user_id,
    )
    db.add(vpa)
    db.commit()
    db.refresh(vpa)
    logger.info("VPA added for user %s: %s", user_id, vpa.vpa)
    user_events.publish_vpa_added(user, vpa)
    return VpaResponse.model_validate(vpa)


def get_vpas_by_user(db: Session, user_id: UUID) -> List[VpaResponse]:
    _find_user_by_id(db, user_id)  # validate user exists
    vpas = db.query(UpiVpa).filter(UpiVpa.user_id == user_id).all()
    return [VpaResponse.model_validate(v) for v in vpas]


def set_vpa_primary(db: Session, user_id: UUID, vpa_id: UUID) -> VpaResponse:
    vpa = db.query(UpiVpa).filter(UpiVpa.id == vpa_id).first()
    if not vpa:
        raise HTTPException(status_code=404, detail=f"VPA not found: {vpa_id}")
    if vpa.user_id != user_id:
        raise HTTPException(status_code=400, detail="VPA does not belong to this user")

    existing_primary = db.query(UpiVpa).filter(
        UpiVpa.user_id == user_id, UpiVpa.is_primary == True  # noqa: E712
    ).first()
    if existing_primary:
        existing_primary.is_primary = False

    vpa.is_primary = True
    db.commit()
    db.refresh(vpa)
    return VpaResponse.model_validate(vpa)


def block_vpa(db: Session, user_id: UUID, vpa_id: UUID) -> VpaResponse:
    vpa = db.query(UpiVpa).filter(UpiVpa.id == vpa_id).first()
    if not vpa:
        raise HTTPException(status_code=404, detail=f"VPA not found: {vpa_id}")
    if vpa.user_id != user_id:
        raise HTTPException(status_code=400, detail="VPA does not belong to this user")
    vpa.status = VpaStatus.BLOCKED
    db.commit()
    db.refresh(vpa)
    logger.warning("VPA blocked: %s for user %s", vpa.vpa, user_id)
    return VpaResponse.model_validate(vpa)


# ── ADMIN ─────────────────────────────────────────────────────────────────────

def get_all_users(db: Session) -> List[UserResponse]:
    return [UserResponse.model_validate(u) for u in db.query(User).all()]


def change_user_status(db: Session, user_id: UUID, new_status: UserStatus) -> UserResponse:
    user = _find_user_by_id(db, user_id)
    user.status = new_status
    if new_status == UserStatus.ACTIVE:
        user.failed_login_attempts = 0
        user.locked_until = None
    db.commit()
    db.refresh(user)
    logger.info("Admin changed status of user %s to %s", user.username, new_status)
    user_events.publish_status_changed(user)
    return UserResponse.model_validate(user)


# ── HELPERS ───────────────────────────────────────────────────────────────────

def _find_user_by_id(db: Session, user_id: UUID) -> User:
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User not found: {user_id}",
        )
    return user
