import json
import logging
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
from typing import Optional

from aiokafka import AIOKafkaProducer
from aiokafka.admin import AIOKafkaAdminClient, NewTopic

from app.config import settings

logger = logging.getLogger(__name__)

_producer: Optional[AIOKafkaProducer] = None


# ─── Event Types ─────────────────────────────────────────────────────────────

class EventType(str, Enum):
    TRANSACTION_CREATED = "TRANSACTION_CREATED"
    TRANSACTION_COMPLETED = "TRANSACTION_COMPLETED"
    TRANSACTION_FLAGGED = "TRANSACTION_FLAGGED"
    TRANSACTION_BLOCKED = "TRANSACTION_BLOCKED"
    TRANSACTION_FAILED = "TRANSACTION_FAILED"


# ─── Producer Lifecycle ───────────────────────────────────────────────────────

async def start_producer():
    global _producer
    _producer = AIOKafkaProducer(
        bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
        acks="all",
        enable_idempotence=True,
        max_in_flight_requests_per_connection=1,
        retries=3,
        value_serializer=lambda v: json.dumps(v, default=_json_default).encode("utf-8"),
        key_serializer=lambda k: k.encode("utf-8") if k else None,
    )
    await _producer.start()
    logger.info("Kafka producer started")
    await _ensure_topic()


async def stop_producer():
    global _producer
    if _producer:
        await _producer.stop()
        logger.info("Kafka producer stopped")


async def _ensure_topic():
    """Create topic if it doesn't exist — mirrors TopicBuilder in KafkaConfig.java."""
    try:
        admin = AIOKafkaAdminClient(
            bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS
        )
        await admin.start()
        existing = await admin.list_topics()
        if settings.KAFKA_TOPIC_TRANSACTION_CREATED not in existing:
            topic = NewTopic(
                name=settings.KAFKA_TOPIC_TRANSACTION_CREATED,
                num_partitions=3,
                replication_factor=1,
            )
            await admin.create_topics([topic])
            logger.info("Created topic: %s", settings.KAFKA_TOPIC_TRANSACTION_CREATED)
        await admin.close()
    except Exception as e:
        logger.warning("Could not create topic (may already exist): %s", e)


def _json_default(obj):
    if isinstance(obj, uuid.UUID):
        return str(obj)
    if isinstance(obj, datetime):
        return obj.isoformat()
    if isinstance(obj, Decimal):
        return float(obj)
    raise TypeError(f"Not serializable: {type(obj)}")


# ─── Event Publisher ──────────────────────────────────────────────────────────

async def _publish(event: dict, transaction_id: str):
    if not _producer:
        logger.error("Kafka producer not initialised — skipping publish")
        return
    try:
        result = await _producer.send_and_wait(
            settings.KAFKA_TOPIC_TRANSACTION_CREATED,
            key=transaction_id,
            value=event,
        )
        logger.info(
            "Published [%s] for txn [%s] → partition=%d offset=%d",
            event.get("event_type"),
            event.get("transaction_ref"),
            result.partition,
            result.offset,
        )
    except Exception as e:
        logger.error(
            "Failed to publish event [%s] for txn [%s]: %s",
            event.get("event_type"),
            event.get("transaction_ref"),
            e,
        )


def _build_event(txn, event_type: EventType) -> dict:
    return {
        "event_type": event_type.value,
        "transaction_id": txn.id,
        "transaction_ref": txn.transaction_ref,
        "user_id": txn.user_id,
        "sender_vpa": txn.sender_vpa,
        "receiver_vpa": txn.receiver_vpa,
        "amount": txn.amount,
        "status": txn.status.value if txn.status else None,
        "is_fraud": txn.is_fraud,
        "fraud_score": txn.fraud_score,
        "rules_triggered": txn.rules_triggered,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


async def publish_created(txn):
    event = {
        "event_type": EventType.TRANSACTION_CREATED.value,
        "transaction_id": txn.id,
        "transaction_ref": txn.transaction_ref,
        "user_id": txn.user_id,
        "sender_vpa": txn.sender_vpa,
        "receiver_vpa": txn.receiver_vpa,
        "amount": txn.amount,
        "status": txn.status.value if txn.status else None,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    await _publish(event, str(txn.id))


async def publish_completed(txn):
    await _publish(_build_event(txn, EventType.TRANSACTION_COMPLETED), str(txn.id))


async def publish_flagged(txn):
    await _publish(_build_event(txn, EventType.TRANSACTION_FLAGGED), str(txn.id))


async def publish_blocked(txn):
    await _publish(_build_event(txn, EventType.TRANSACTION_BLOCKED), str(txn.id))


async def publish_failed(txn):
    await _publish(_build_event(txn, EventType.TRANSACTION_FAILED), str(txn.id))
