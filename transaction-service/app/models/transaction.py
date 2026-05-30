import uuid
import enum
from datetime import datetime

from sqlalchemy import (
    Column, String, Numeric, Boolean, Float, Text,
    DateTime, Index, Enum as SAEnum
)
from sqlalchemy.dialects.postgresql import UUID

from app.database import Base


class TransactionStatus(str, enum.Enum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    FLAGGED = "FLAGGED"
    BLOCKED = "BLOCKED"


class TransactionType(str, enum.Enum):
    P2P = "P2P"
    P2M = "P2M"
    P2B = "P2B"
    COLLECT = "COLLECT"


class Transaction(Base):
    __tablename__ = "transactions"

    __table_args__ = (
        Index("idx_txn_sender_vpa",   "sender_vpa"),
        Index("idx_txn_receiver_vpa", "receiver_vpa"),
        Index("idx_txn_user_id",      "user_id"),
        Index("idx_txn_created_at",   "created_at"),
        Index("idx_txn_status",       "status"),
    )

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        nullable=False,
    )
    transaction_ref = Column(String(50), unique=True, nullable=False)
    user_id = Column(UUID(as_uuid=True), nullable=False)
    sender_vpa = Column(String(100), nullable=False)
    receiver_vpa = Column(String(100), nullable=False)
    amount = Column(Numeric(precision=15, scale=2), nullable=False)
    description = Column(String(255), nullable=True)

    status = Column(
        SAEnum(TransactionStatus, name="transactionstatus"),
        nullable=False,
        default=TransactionStatus.PENDING,
    )
    transaction_type = Column(
        SAEnum(TransactionType, name="transactiontype"),
        nullable=False,
        default=TransactionType.P2P,
    )

    # Fraud fields
    is_fraud = Column(Boolean, nullable=True)
    fraud_score = Column(Float, nullable=True)
    rules_triggered = Column(String(500), nullable=True)
    fraud_explanation = Column(Text, nullable=True)

    # Device metadata
    device_id = Column(String(100), nullable=True)
    ip_address = Column(String(50), nullable=True)
    location = Column(String(100), nullable=True)
    user_agent = Column(String(300), nullable=True)

    created_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
