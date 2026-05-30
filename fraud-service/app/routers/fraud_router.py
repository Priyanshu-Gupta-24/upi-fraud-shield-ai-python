import logging
import uuid
from typing import List

from fastapi import APIRouter, Depends, Path, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.fraud_alert import AlertStatus
from app.schemas.fraud import FraudCheckRequest, FraudCheckResponse, FraudAlertResponse, UpdateAlertStatusRequest
from app.services.fraud_analysis_service import (
    analyze_transaction,
    get_all_alerts,
    get_open_alerts,
    update_alert_status,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/fraud", tags=["Fraud"])


@router.post(
    "/check",
    response_model=FraudCheckResponse,
    summary="Main endpoint — runs rules engine + RAG + LLM, returns fraud verdict",
)
async def check_fraud(
    request: FraudCheckRequest,
    db: AsyncSession = Depends(get_db),
):
    logger.info("Fraud check request for txn: %s", request.transaction_ref)
    return await analyze_transaction(request, db)


@router.get(
    "/alerts",
    response_model=List[FraudAlertResponse],
    summary="Get all fraud alerts — for dashboard",
)
async def get_alerts(db: AsyncSession = Depends(get_db)):
    return await get_all_alerts(db)


@router.get(
    "/alerts/open",
    response_model=List[FraudAlertResponse],
    summary="Get only OPEN (unreviewed) alerts",
)
async def get_open(db: AsyncSession = Depends(get_db)):
    return await get_open_alerts(db)


@router.patch(
    "/alerts/{alert_id}/status",
    response_model=FraudAlertResponse,
    summary="Update alert status — REVIEWED, CONFIRMED, DISMISSED",
)
async def update_status(
    alert_id: uuid.UUID = Path(...),
    body: UpdateAlertStatusRequest = ...,
    db: AsyncSession = Depends(get_db),
):
    new_status = AlertStatus(body.status.upper())
    return await update_alert_status(alert_id, new_status, db)


@router.get(
    "/health",
    summary="Public health check",
)
async def health():
    return {
        "status": "UP",
        "service": "fraud-service",
        "port": "8083",
    }
