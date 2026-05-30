import logging
import random
import uuid
from datetime import datetime
from typing import List

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.clients.fraud_client import check_fraud
from app.kafka import (
    publish_created,
    publish_completed,
    publish_flagged,
    publish_blocked,
    publish_failed,
)
from app.models.transaction import Transaction, TransactionStatus, TransactionType
from app.schemas.transaction import (
    CreateTransactionRequest,
    FraudCheckRequest,
    FraudCheckResponse,
    TransactionResponse,
    TransactionSummaryResponse,
)

logger = logging.getLogger(__name__)

_RANDOM = random.Random()


def _generate_transaction_ref() -> str:
    """Mirrors generateTransactionRef() in Java service."""
    date_part = datetime.now().strftime("%Y%m%d")
    rand_part = f"{_RANDOM.randint(0, 9999):04d}"
    return date_part + rand_part


def _to_response(txn: Transaction) -> TransactionResponse:
    return TransactionResponse(
        id=txn.id,
        transaction_ref=txn.transaction_ref,
        user_id=txn.user_id,
        sender_vpa=txn.sender_vpa,
        receiver_vpa=txn.receiver_vpa,
        amount=txn.amount,
        description=txn.description,
        status=txn.status,
        transaction_type=txn.transaction_type,
        is_fraud=txn.is_fraud,
        fraud_score=txn.fraud_score,
        rules_triggered=txn.rules_triggered,
        fraud_explanation=txn.fraud_explanation,
        created_at=txn.created_at,
        completed_at=txn.completed_at,
    )


def _to_summary(txn: Transaction) -> TransactionSummaryResponse:
    return TransactionSummaryResponse(
        id=txn.id,
        transaction_ref=txn.transaction_ref,
        sender_vpa=txn.sender_vpa,
        receiver_vpa=txn.receiver_vpa,
        amount=txn.amount,
        status=txn.status,
        is_fraud=txn.is_fraud,
        fraud_score=txn.fraud_score,
        created_at=txn.created_at,
    )


# ─── CREATE TRANSACTION ───────────────────────────────────────────────────────

async def create_transaction(
    req: CreateTransactionRequest,
    db: AsyncSession,
) -> TransactionResponse:
    logger.info(
        "New transaction: %s -> %s Rs%s",
        req.sender_vpa, req.receiver_vpa, req.amount,
    )

    # 1. Save as PENDING
    txn = Transaction(
        id=uuid.uuid4(),
        transaction_ref=_generate_transaction_ref(),
        user_id=req.user_id,
        sender_vpa=req.sender_vpa,
        receiver_vpa=req.receiver_vpa,
        amount=req.amount,
        description=req.description,
        transaction_type=req.transaction_type,
        status=TransactionStatus.PENDING,
        device_id=req.device_id,
        ip_address=req.ip_address,
        location=req.location,
        user_agent=req.user_agent,
        created_at=datetime.now(),
    )
    db.add(txn)
    await db.flush()
    logger.debug("Saved PENDING: %s", txn.transaction_ref)

    # 2. Publish TRANSACTION_CREATED to Kafka
    await publish_created(txn)

    # 3. Mark PROCESSING
    txn.status = TransactionStatus.PROCESSING
    await db.flush()

    # 4. Call fraud-service — NEVER throws (fallback returns ALLOW)
    fraud_req = FraudCheckRequest(
        transaction_id=txn.id,
        transaction_ref=txn.transaction_ref,
        user_id=txn.user_id,
        sender_vpa=txn.sender_vpa,
        receiver_vpa=txn.receiver_vpa,
        amount=txn.amount,
        transaction_type=txn.transaction_type,
        device_id=txn.device_id,
        ip_address=txn.ip_address,
        location=txn.location,
        created_at=txn.created_at,
    )
    fraud_resp: FraudCheckResponse = await check_fraud(fraud_req)

    logger.info(
        "Fraud result for [%s]: fraud=%s score=%s recommendation=%s",
        txn.transaction_ref,
        fraud_resp.fraud,
        fraud_resp.fraud_score,
        fraud_resp.recommendation,
    )

    # 5. Write fraud verdict onto the transaction
    txn.is_fraud = fraud_resp.fraud
    txn.fraud_score = fraud_resp.fraud_score
    txn.fraud_explanation = fraud_resp.explanation

    if fraud_resp.triggered_rules:
        txn.rules_triggered = ",".join(fraud_resp.triggered_rules)

    # 6. Final status based on recommendation
    now = datetime.now()
    recommendation = (fraud_resp.recommendation or "ALLOW").upper()

    if recommendation == "BLOCK":
        txn.status = TransactionStatus.BLOCKED
        txn.completed_at = now
        await db.flush()
        await publish_blocked(txn)
        logger.warning("BLOCKED: %s", txn.transaction_ref)

    elif recommendation == "FLAG":
        txn.status = TransactionStatus.FLAGGED
        txn.completed_at = now
        await db.flush()
        await publish_flagged(txn)
        logger.warning("FLAGGED: %s", txn.transaction_ref)

    else:
        txn.status = TransactionStatus.COMPLETED
        txn.completed_at = now
        await db.flush()
        await publish_completed(txn)
        logger.info("COMPLETED: %s", txn.transaction_ref)

    await db.commit()
    await db.refresh(txn)
    return _to_response(txn)


# ─── READ OPERATIONS ──────────────────────────────────────────────────────────

async def get_by_id(txn_id: uuid.UUID, db: AsyncSession) -> Transaction:
    result = await db.execute(
        select(Transaction).where(Transaction.id == txn_id)
    )
    txn = result.scalar_one_or_none()
    if not txn:
        from app.exceptions import ResourceNotFoundException
        raise ResourceNotFoundException(f"Transaction not found: {txn_id}")
    return txn


async def get_transaction_by_id(txn_id: uuid.UUID, db: AsyncSession) -> TransactionResponse:
    return _to_response(await get_by_id(txn_id, db))


async def get_transaction_by_ref(ref: str, db: AsyncSession) -> TransactionResponse:
    result = await db.execute(
        select(Transaction).where(Transaction.transaction_ref == ref)
    )
    txn = result.scalar_one_or_none()
    if not txn:
        from app.exceptions import ResourceNotFoundException
        raise ResourceNotFoundException(f"Transaction not found with ref: {ref}")
    return _to_response(txn)


async def get_by_user_id(
    user_id: uuid.UUID, db: AsyncSession
) -> List[TransactionSummaryResponse]:
    result = await db.execute(
        select(Transaction)
        .where(Transaction.user_id == user_id)
        .order_by(Transaction.created_at.desc())
    )
    return [_to_summary(t) for t in result.scalars().all()]


async def get_recent_by_user_id(
    user_id: uuid.UUID, limit: int, db: AsyncSession
) -> List[TransactionSummaryResponse]:
    result = await db.execute(
        select(Transaction)
        .where(Transaction.user_id == user_id)
        .order_by(Transaction.created_at.desc())
        .limit(limit)
    )
    return [_to_summary(t) for t in result.scalars().all()]


async def get_all_fraudulent(db: AsyncSession) -> List[TransactionSummaryResponse]:
    result = await db.execute(
        select(Transaction)
        .where(Transaction.is_fraud == True)  # noqa: E712
        .order_by(Transaction.created_at.desc())
    )
    return [_to_summary(t) for t in result.scalars().all()]


async def get_by_status(
    status: TransactionStatus, db: AsyncSession
) -> List[TransactionSummaryResponse]:
    result = await db.execute(
        select(Transaction)
        .where(Transaction.status == status)
        .order_by(Transaction.created_at.desc())
    )
    return [_to_summary(t) for t in result.scalars().all()]
