import logging
import uuid
from datetime import datetime
from typing import List

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.fraud_alert import FraudAlert, AlertStatus
from app.rules import evaluate as rules_evaluate
from app.schemas.fraud import (
    FraudCheckRequest,
    FraudCheckResponse,
    FraudAlertResponse,
    RuleResult,
)
from app.services import explanation_service, rag_service
from app.kafka import producer as kafka_producer

logger = logging.getLogger(__name__)

BLOCK_THRESHOLD = 0.70
FLAG_THRESHOLD = 0.40


def _determine_recommendation(score: float) -> str:
    if score >= BLOCK_THRESHOLD:
        return "BLOCK"
    if score >= FLAG_THRESHOLD:
        return "FLAG"
    return "ALLOW"


async def analyze_transaction(
    request: FraudCheckRequest, db: AsyncSession
) -> FraudCheckResponse:
    """
    Full 8-step fraud analysis pipeline.
    Mirrors FraudAnalysisService.analyzeTransaction() exactly.

    Steps:
    1. Rules Engine   — deterministic, <5ms
    2. Score calc     — weighted sum, capped at 1.0
    3. Recommendation — ALLOW / FLAG / BLOCK
    4. RAG            — 3-category context (only if rules fired)
    5. LLM            — 3-section structured explanation
    6. Persist        — FraudAlert (only if isFraud)
    7. Kafka          — fraud-alerts topic
    8. Response
    """
    logger.info(
        "Analyzing txn: %s Rs%s %s → %s",
        request.transaction_ref, request.amount, request.sender_vpa, request.receiver_vpa,
    )

    # 1. Run all 10 rules
    all_results: List[RuleResult] = rules_evaluate(request)
    triggered = [r for r in all_results if r.triggered]

    # 2. Calculate fraud score (sum of contributions, capped at 1.0)
    raw_score = sum(r.score_contribution for r in triggered)
    fraud_score = min(raw_score, 1.0)

    # 3. Determine recommendation
    recommendation = _determine_recommendation(fraud_score)
    is_fraud = fraud_score >= FLAG_THRESHOLD

    logger.info(
        "Score=%.2f Recommendation=%s Rules triggered=%d",
        fraud_score, recommendation, len(triggered),
    )

    # 4 & 5. Generate explanation
    if not triggered:
        explanation = (
            "Transaction passed all fraud detection checks. "
            "No suspicious patterns detected against RBI/NPCI guidelines."
        )
    else:
        rag_context = rag_service.retrieve_context(request, triggered, recommendation)
        explanation = explanation_service.generate_explanation(
            request, triggered, fraud_score, recommendation, rag_context
        )

    # 6. Persist fraud alert (only for flagged/blocked)
    if is_fraud:
        await _save_fraud_alert(request, triggered, fraud_score, explanation, recommendation, db)

    # 7. Build response
    triggered_codes = [r.rule_code for r in triggered]

    response = FraudCheckResponse(
        fraud=is_fraud,
        fraud_score=fraud_score,
        triggered_rules=triggered_codes,
        explanation=explanation,
        recommendation=recommendation,
    )

    logger.info(
        "Analysis complete for %s: %s (score=%.2f, triggered=%s)",
        request.transaction_ref, recommendation, fraud_score, triggered_codes,
    )

    return response


async def _save_fraud_alert(
    req: FraudCheckRequest,
    triggered: List[RuleResult],
    score: float,
    explanation: str,
    recommendation: str,
    db: AsyncSession,
):
    """Persist alert + publish to Kafka. Mirrors saveFraudAlert()."""
    try:
        rules_csv = ",".join(r.rule_code for r in triggered)
        alert = FraudAlert(
            id=uuid.uuid4(),
            transaction_id=req.transaction_id,
            transaction_ref=req.transaction_ref,
            sender_vpa=req.sender_vpa,
            receiver_vpa=req.receiver_vpa,
            amount=req.amount,
            fraud_score=score,
            rules_triggered=rules_csv,
            explanation=explanation,
            status=AlertStatus.OPEN,
            created_at=datetime.now(),
        )
        db.add(alert)
        await db.flush()
        await db.refresh(alert)

        # Kafka publish (fire-and-forget, doesn't block)
        await kafka_producer.publish_fraud_alert(alert, recommendation)
        logger.info("Fraud alert saved and published for txn: %s", req.transaction_ref)

    except Exception as e:
        logger.error("Failed to save fraud alert for %s: %s", req.transaction_ref, e)


# ─── Dashboard queries ────────────────────────────────────────────────────────

async def get_all_alerts(db: AsyncSession) -> List[FraudAlertResponse]:
    result = await db.execute(
        select(FraudAlert).order_by(FraudAlert.created_at.desc())
    )
    return [FraudAlertResponse.model_validate(a) for a in result.scalars().all()]


async def get_open_alerts(db: AsyncSession) -> List[FraudAlertResponse]:
    result = await db.execute(
        select(FraudAlert)
        .where(FraudAlert.status == AlertStatus.OPEN)
        .order_by(FraudAlert.created_at.desc())
    )
    return [FraudAlertResponse.model_validate(a) for a in result.scalars().all()]


async def update_alert_status(
    alert_id: uuid.UUID, new_status: AlertStatus, db: AsyncSession
) -> FraudAlertResponse:
    result = await db.execute(
        select(FraudAlert).where(FraudAlert.id == alert_id)
    )
    alert = result.scalar_one_or_none()
    if not alert:
        raise ValueError(f"Alert not found: {alert_id}")
    alert.status = new_status
    await db.flush()
    await db.refresh(alert)
    return FraudAlertResponse.model_validate(alert)
