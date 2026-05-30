import logging
from typing import Optional

import httpx

from app.config import settings
from app.schemas.transaction import FraudCheckRequest, FraudCheckResponse

logger = logging.getLogger(__name__)

_FALLBACK_RESPONSE = FraudCheckResponse(
    fraud=False,
    fraud_score=0.0,
    triggered_rules=[],
    recommendation="ALLOW",
    explanation=(
        "Fraud check service temporarily unavailable. "
        "Transaction allowed by default. Kindly review manually."
    ),
)


async def check_fraud(request: FraudCheckRequest) -> FraudCheckResponse:
    """
    Calls fraud-service POST /api/fraud/check.
    Mirrors FraudServiceClient + FraudServiceFallbackFactory:
    NEVER raises — returns safe ALLOW default on any failure.
    """
    try:
        async with httpx.AsyncClient(
            base_url=settings.FRAUD_SERVICE_URL,
            timeout=httpx.Timeout(
                connect=settings.FRAUD_SERVICE_CONNECT_TIMEOUT,
                read=settings.FRAUD_SERVICE_READ_TIMEOUT,
                write=10.0,
                pool=5.0,
            ),
        ) as client:
            payload = request.model_dump(mode="json")
            # Convert UUID and Decimal to serialisable types
            payload["transaction_id"] = str(payload["transaction_id"])
            payload["user_id"] = str(payload["user_id"])
            payload["amount"] = float(payload["amount"])
            if payload.get("created_at"):
                payload["created_at"] = (
                    payload["created_at"].isoformat()
                    if hasattr(payload["created_at"], "isoformat")
                    else str(payload["created_at"])
                )
            payload["transaction_type"] = (
                payload["transaction_type"].value
                if hasattr(payload["transaction_type"], "value")
                else payload["transaction_type"]
            )

            resp = await client.post("/api/fraud/check", json=payload)
            resp.raise_for_status()
            data = resp.json()
            return FraudCheckResponse(**data)

    except Exception as e:
        logger.warning(
            "Fraud service call failed — defaulting to ALLOW. Error: %s", e
        )
        return _FALLBACK_RESPONSE
