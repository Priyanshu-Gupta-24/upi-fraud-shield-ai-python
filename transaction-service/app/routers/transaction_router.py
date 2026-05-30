import uuid
import logging
from typing import List

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.transaction import TransactionStatus
from app.schemas.transaction import (
    CreateTransactionRequest,
    TransactionResponse,
    TransactionSummaryResponse,
)
from app.security.auth import require_authenticated, require_admin_or_analyst
from app.services import (
    create_transaction,
    get_transaction_by_id,
    get_transaction_by_ref,
    get_by_user_id,
    get_recent_by_user_id,
    get_all_fraudulent,
    get_by_status,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/transactions", tags=["Transactions"])


@router.post(
    "",
    response_model=TransactionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit a new UPI transaction for processing + fraud check",
)
async def create_transaction_endpoint(
    request: CreateTransactionRequest,
    db: AsyncSession = Depends(get_db),
    _user=Depends(require_authenticated),
):
    logger.info(
        "Create transaction: %s → %s ₹%s",
        request.sender_vpa, request.receiver_vpa, request.amount,
    )
    return await create_transaction(request, db)


@router.get(
    "/{txn_id}",
    response_model=TransactionResponse,
    summary="Get full transaction details including fraud explanation",
)
async def get_by_id(
    txn_id: uuid.UUID = Path(...),
    db: AsyncSession = Depends(get_db),
    _user=Depends(require_authenticated),
):
    return await get_transaction_by_id(txn_id, db)


@router.get(
    "/ref/{ref}",
    response_model=TransactionResponse,
    summary="Get transaction by UPI reference number",
)
async def get_by_ref(
    ref: str = Path(...),
    db: AsyncSession = Depends(get_db),
    _user=Depends(require_authenticated),
):
    return await get_transaction_by_ref(ref, db)


@router.get(
    "/user/{user_id}",
    response_model=List[TransactionSummaryResponse],
    summary="Get all transactions for a user",
)
async def get_by_user(
    user_id: uuid.UUID = Path(...),
    db: AsyncSession = Depends(get_db),
    _user=Depends(require_authenticated),
):
    return await get_by_user_id(user_id, db)


@router.get(
    "/user/{user_id}/recent",
    response_model=List[TransactionSummaryResponse],
    summary="Get recent N transactions for a user",
)
async def get_recent(
    user_id: uuid.UUID = Path(...),
    limit: int = Query(default=10, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    _user=Depends(require_authenticated),
):
    return await get_recent_by_user_id(user_id, limit, db)


@router.get(
    "/fraudulent",
    response_model=List[TransactionSummaryResponse],
    summary="Get all fraud-flagged transactions — ADMIN/ANALYST only",
)
async def get_fraudulent(
    db: AsyncSession = Depends(get_db),
    _user=Depends(require_admin_or_analyst),
):
    return await get_all_fraudulent(db)


@router.get(
    "/status/{txn_status}",
    response_model=List[TransactionSummaryResponse],
    summary="Get transactions by status — ADMIN/ANALYST only",
)
async def get_by_txn_status(
    txn_status: str = Path(...),
    db: AsyncSession = Depends(get_db),
    _user=Depends(require_admin_or_analyst),
):
    status_enum = TransactionStatus(txn_status.upper())
    return await get_by_status(status_enum, db)


@router.get(
    "/health",
    summary="Public health check",
    include_in_schema=True,
)
async def health():
    return {
        "status": "UP",
        "service": "transaction-service",
        "port": "8082",
    }
