import uuid
from datetime import datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator

from app.models.transaction import TransactionStatus, TransactionType


# ─── Request Schemas ────────────────────────────────────────────────────────

class CreateTransactionRequest(BaseModel):
    user_id: uuid.UUID = Field(..., description="User ID is required")
    sender_vpa: str = Field(..., min_length=1, description="Sender VPA is required")
    receiver_vpa: str = Field(..., min_length=1, description="Receiver VPA is required")
    amount: Decimal = Field(..., ge=Decimal("1.00"), le=Decimal("200000.00"))
    description: Optional[str] = Field(None, max_length=255)
    transaction_type: TransactionType = TransactionType.P2P
    device_id: Optional[str] = None
    ip_address: Optional[str] = None
    location: Optional[str] = None
    user_agent: Optional[str] = None

    @field_validator("sender_vpa", "receiver_vpa")
    @classmethod
    def validate_vpa(cls, v: str) -> str:
        import re
        pattern = r"^[a-zA-Z0-9._-]+@[a-zA-Z]+$"
        if not re.match(pattern, v):
            raise ValueError("Invalid VPA format")
        return v


class FraudCheckRequest(BaseModel):
    transaction_id: uuid.UUID
    transaction_ref: str
    user_id: uuid.UUID
    sender_vpa: str
    receiver_vpa: str
    amount: Decimal
    transaction_type: TransactionType
    device_id: Optional[str] = None
    ip_address: Optional[str] = None
    location: Optional[str] = None
    created_at: Optional[datetime] = None


# ─── Response Schemas ────────────────────────────────────────────────────────

class FraudCheckResponse(BaseModel):
    fraud: bool
    fraud_score: float
    triggered_rules: List[str] = []
    explanation: Optional[str] = None
    recommendation: str  # ALLOW, FLAG, BLOCK


class TransactionResponse(BaseModel):
    id: uuid.UUID
    transaction_ref: str
    user_id: uuid.UUID
    sender_vpa: str
    receiver_vpa: str
    amount: Decimal
    description: Optional[str] = None
    status: TransactionStatus
    transaction_type: TransactionType
    is_fraud: Optional[bool] = None
    fraud_score: Optional[float] = None
    rules_triggered: Optional[str] = None
    fraud_explanation: Optional[str] = None
    created_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class TransactionSummaryResponse(BaseModel):
    id: uuid.UUID
    transaction_ref: str
    sender_vpa: str
    receiver_vpa: str
    amount: Decimal
    status: TransactionStatus
    is_fraud: Optional[bool] = None
    fraud_score: Optional[float] = None
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


# ─── Error Schema ─────────────────────────────────────────────────────────────

class ErrorResponse(BaseModel):
    status: int
    error: str
    message: str
    path: str
    timestamp: datetime
    field_errors: Optional[dict] = None
