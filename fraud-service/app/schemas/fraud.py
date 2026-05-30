import uuid
from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel

from app.models.fraud_alert import AlertStatus


# ─── Request Schemas ──────────────────────────────────────────────────────────

class FraudCheckRequest(BaseModel):
    transaction_id: uuid.UUID
    transaction_ref: str
    user_id: uuid.UUID
    sender_vpa: str
    receiver_vpa: str
    amount: Decimal
    transaction_type: str
    device_id: Optional[str] = None
    ip_address: Optional[str] = None
    location: Optional[str] = None
    created_at: Optional[datetime] = None


# ─── Internal DTOs ────────────────────────────────────────────────────────────

class RuleResult(BaseModel):
    rule_code: str
    triggered: bool
    score_contribution: float
    reason: str


# ─── Response Schemas ─────────────────────────────────────────────────────────

class FraudCheckResponse(BaseModel):
    fraud: bool
    fraud_score: float
    triggered_rules: List[str] = []
    explanation: Optional[str] = None
    recommendation: str  # ALLOW, FLAG, BLOCK


class FraudAlertResponse(BaseModel):
    id: uuid.UUID
    transaction_id: uuid.UUID
    transaction_ref: str
    sender_vpa: str
    receiver_vpa: str
    amount: Decimal
    fraud_score: float
    rules_triggered: Optional[str] = None
    explanation: Optional[str] = None
    status: AlertStatus
    created_at: datetime

    model_config = {"from_attributes": True}


class UpdateAlertStatusRequest(BaseModel):
    status: str
