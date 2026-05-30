from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, require_admin
from app.models.user import User, UserStatus
from app.schemas.user import (
    ChangePasswordRequest,
    ChangeStatusRequest,
    UpdateUserRequest,
    UserResponse,
    VpaRequest,
    VpaResponse,
)
from app.services import user_service

router = APIRouter(prefix="/api/users", tags=["users"])


@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)):
    return UserResponse.model_validate(current_user)


@router.get("", response_model=List[UserResponse])
def get_all_users(
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    return user_service.get_all_users(db)


@router.get("/{user_id}", response_model=UserResponse)
def get_user(
    user_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return user_service.get_user_by_id(db, user_id)


@router.put("/{user_id}", response_model=UserResponse)
def update_user(
    user_id: UUID,
    req: UpdateUserRequest,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return user_service.update_user(db, user_id, req)


@router.post("/{user_id}/change-password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(
    user_id: UUID,
    req: ChangePasswordRequest,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    user_service.change_password(db, user_id, req)


@router.get("/{user_id}/vpas", response_model=List[VpaResponse])
def get_vpas(
    user_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return user_service.get_vpas_by_user(db, user_id)


@router.post("/{user_id}/vpas", response_model=VpaResponse, status_code=status.HTTP_201_CREATED)
def add_vpa(
    user_id: UUID,
    req: VpaRequest,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return user_service.add_vpa(db, user_id, req)


@router.put("/{user_id}/vpas/{vpa_id}/primary", response_model=VpaResponse)
def set_primary_vpa(
    user_id: UUID,
    vpa_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return user_service.set_vpa_primary(db, user_id, vpa_id)


@router.patch("/{user_id}/vpas/{vpa_id}/block", response_model=VpaResponse)
def block_vpa(
    user_id: UUID,
    vpa_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return user_service.block_vpa(db, user_id, vpa_id)


@router.patch("/{user_id}/status", response_model=UserResponse)
def change_status(
    user_id: UUID,
    req: ChangeStatusRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    new_status = UserStatus[req.status.upper()]
    return user_service.change_user_status(db, user_id, new_status)
