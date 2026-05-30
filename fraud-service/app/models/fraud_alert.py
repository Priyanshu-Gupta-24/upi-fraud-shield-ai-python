import uuid
import enum
from datetime import datetime

from sqlalchemy import Column, String, Numeric, Float, Text, DateTime, Index, Enum as SAEnum
from sqlalchemy.dialects.postgresql import UUID

from app.database import Base


class AlertStatus(str, enum.Enum):
    OPEN = "OPEN"
    REVIEWED = "REVIEWED"
    CONFIRMED = "CONFIRMED"
    DISMISSED = "DISMISSED"


class FraudAlert(Base):
    __tablename__ = "fraud_alerts"

    __table_args__ = (
        Index("idx_alert_transaction_id", "transaction_id"),
        Index("idx_alert_sender_vpa",     "sender_vpa"),
        Index("idx_alert_created_at",     "created_at"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    transaction_id = Column(UUID(as_uuid=True), nullable=False)
    transaction_ref = Column(String(50), nullable=False)
    sender_vpa = Column(String(100), nullable=False)
    receiver_vpa = Column(String(100), nullable=False)
    amount = Column(Numeric(precision=15, scale=2), nullable=False)
    fraud_score = Column(Float, nullable=False)
    rules_triggered = Column(String(500), nullable=True)
    explanation = Column(Text, nullable=True)
    status = Column(SAEnum(AlertStatus, name="alertstatus"), nullable=False, default=AlertStatus.OPEN)
    created_at = Column(DateTime, nullable=False, default=datetime.now)
