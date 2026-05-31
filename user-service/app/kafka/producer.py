import asyncio
import json
import logging
from datetime import datetime
from typing import Any, Dict
from uuid import UUID

from aiokafka import AIOKafkaProducer

from app.core.config import settings

logger = logging.getLogger(__name__)

_producer: AIOKafkaProducer | None = None


def _json_serializer(value: Any) -> bytes:
    def default(obj):
        if isinstance(obj, UUID):
            return str(obj)
        if isinstance(obj, datetime):
            return obj.isoformat()
        raise TypeError(f"Object of type {type(obj)} is not JSON serializable")

    return json.dumps(value, default=default).encode("utf-8")


async def get_producer() -> AIOKafkaProducer:
    global _producer
    if _producer is None:
        _producer = AIOKafkaProducer(
            bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
            value_serializer=_json_serializer,
            key_serializer=lambda k: k.encode("utf-8") if k else None,
            enable_idempotence=True,
            acks="all",
        )
        await _producer.start()
        logger.info("Kafka producer started")
        await _ensure_topic()
    return _producer


async def _ensure_topic():
    from aiokafka.admin import AIOKafkaAdminClient, NewTopic
    try:
        admin = AIOKafkaAdminClient(
            bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS
        )
        await admin.start()
        existing = await admin.list_topics()
        if settings.KAFKA_TOPIC_USER_EVENTS not in existing:
            topic = NewTopic(
                name=settings.KAFKA_TOPIC_USER_EVENTS,
                num_partitions=3,
                replication_factor=1,
            )
            await admin.create_topics([topic])
            logger.info("Created topic: %s", settings.KAFKA_TOPIC_USER_EVENTS)
        await admin.close()
    except Exception as e:
        logger.warning("Could not create topic: %s", e)


async def stop_producer():
    global _producer
    if _producer is not None:
        await _producer.stop()
        _producer = None
        logger.info("Kafka producer stopped")


async def publish_event(topic: str, key: str, event: Dict[str, Any]):
    try:
        producer = await get_producer()
        record_metadata = await producer.send_and_wait(topic, value=event, key=key)
        logger.info(
            "Published event [%s] → topic=%s partition=%d offset=%d",
            event.get("eventType"),
            topic,
            record_metadata.partition,
            record_metadata.offset,
        )
    except Exception as e:
        logger.error("Failed to publish event to %s: %s", topic, e)
