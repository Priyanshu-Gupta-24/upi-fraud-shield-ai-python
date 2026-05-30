import json
import logging
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

from aiokafka import AIOKafkaProducer
from aiokafka.admin import AIOKafkaAdminClient, NewTopic

from app.config import settings

logger = logging.getLogger(__name__)

_producer: Optional[AIOKafkaProducer] = None


def _json_default(obj):
    if isinstance(obj, uuid.UUID):
        return str(obj)
    if isinstance(obj, datetime):
        return obj.isoformat()
    if isinstance(obj, Decimal):
        return float(obj)
    raise TypeError(f"Not serializable: {type(obj)}")


async def start_producer():
    global _producer
    _producer = AIOKafkaProducer(
        bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
        acks="all",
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
    try:
        admin = AIOKafkaAdminClient(bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS)
        await admin.start()
        existing = await admin.list_topics()
        if settings.KAFKA_TOPIC_FRAUD_ALERTS not in existing:
            topic = NewTopic(name=settings.KAFKA_TOPIC_FRAUD_ALERTS, num_partitions=3, replication_factor=1)
            await admin.create_topics([topic])
            logger.info("Created topic: %s", settings.KAFKA_TOPIC_FRAUD_ALERTS)
        await admin.close()
    except Exception as e:
        logger.warning("Could not create topic (may already exist): %s", e)


async def publish_fraud_alert(alert, recommendation: str):
    """
    Publishes fraud alert event to Kafka.
    Mirrors FraudAlertPublisher.publishAlert() exactly.
    """
    if not _producer:
        logger.error("Kafka producer not initialised — skipping publish")
        return
    try:
        event = {
            "event_type": "FRAUD_ALERT",
            "alert_id": alert.id,
            "transaction_id": alert.transaction_id,
            "transaction_ref": alert.transaction_ref,
            "sender_vpa": alert.sender_vpa,
            "receiver_vpa": alert.receiver_vpa,
            "amount": alert.amount,
            "fraud_score": alert.fraud_score,
            "rules_triggered": alert.rules_triggered,
            "recommendation": recommendation,
        }
        result = await _producer.send_and_wait(
            settings.KAFKA_TOPIC_FRAUD_ALERTS,
            key=str(alert.transaction_id),
            value=event,
        )
        logger.info(
            "Published fraud alert for txn %s → topic=%s partition=%d offset=%d",
            alert.transaction_ref,
            settings.KAFKA_TOPIC_FRAUD_ALERTS,
            result.partition,
            result.offset,
        )
    except Exception as e:
        logger.error("Failed to publish fraud alert for txn %s: %s", alert.transaction_ref, e)
