import logging
from datetime import datetime, timedelta
from typing import List

from sqlalchemy import text

from app.config import settings
from app.database import sync_engine
from app.schemas.fraud import FraudCheckRequest, RuleResult

logger = logging.getLogger(__name__)


def _query_count(sql: str, params: dict) -> int:
    """Execute a COUNT query using the sync engine (mirrors JdbcTemplate.queryForObject)."""
    with sync_engine.connect() as conn:
        result = conn.execute(text(sql), params)
        row = result.fetchone()
        return int(row[0]) if row and row[0] is not None else 0


def _query_sum(sql: str, params: dict) -> float:
    """Execute a SUM query using the sync engine."""
    with sync_engine.connect() as conn:
        result = conn.execute(text(sql), params)
        row = result.fetchone()
        return float(row[0]) if row and row[0] is not None else 0.0


def evaluate(request: FraudCheckRequest) -> List[RuleResult]:
    """
    Evaluates all 10 rules against the transaction.
    Returns list of RuleResult — one per rule (triggered or not).
    Mirrors FraudRulesEngine.evaluate() exactly.
    """
    results = [
        _check_high_amount(request),
        _check_velocity_5min(request),
        _check_velocity_1hr(request),
        _check_daily_amount_limit(request),
        _check_odd_hours(request),
        _check_new_device(request),
        _check_round_amount(request),
        _check_new_receiver_vpa(request),
        _check_multiple_new_vpas(request),
        _check_first_time_high_amount(request),
    ]

    triggered_count = sum(1 for r in results if r.triggered)
    logger.debug(
        "Rules evaluation for %s: %d/%d rules triggered",
        request.transaction_ref, triggered_count, len(results),
    )
    return results


# ─── Rule 1: High Amount ──────────────────────────────────────────────────────
def _check_high_amount(req: FraudCheckRequest) -> RuleResult:
    amount = float(req.amount)
    triggered = amount > settings.FRAUD_HIGH_AMOUNT_THRESHOLD
    return RuleResult(
        rule_code="RULE_HIGH_AMOUNT",
        triggered=triggered,
        score_contribution=0.35 if triggered else 0.0,
        reason=(
            f"Amount Rs{amount:.0f} exceeds threshold Rs{settings.FRAUD_HIGH_AMOUNT_THRESHOLD:.0f}"
            if triggered else "Amount within normal range"
        ),
    )


# ─── Rule 2: Velocity 5 minutes ───────────────────────────────────────────────
def _check_velocity_5min(req: FraudCheckRequest) -> RuleResult:
    try:
        since = datetime.now() - timedelta(minutes=5)
        count = _query_count(
            """
            SELECT COUNT(*) FROM transactions
            WHERE sender_vpa = :vpa AND created_at >= :since
            AND status NOT IN ('FAILED', 'BLOCKED')
            """,
            {"vpa": req.sender_vpa, "since": since},
        )
        triggered = count >= settings.FRAUD_VELOCITY_5MIN_LIMIT
        return RuleResult(
            rule_code="RULE_VELOCITY_5MIN",
            triggered=triggered,
            score_contribution=0.40 if triggered else 0.0,
            reason=(
                f"{count} transactions in last 5 minutes (limit: {settings.FRAUD_VELOCITY_5MIN_LIMIT})"
                if triggered else "Normal transaction velocity"
            ),
        )
    except Exception as e:
        logger.warning("Velocity 5min check failed: %s", e)
        return RuleResult(rule_code="RULE_VELOCITY_5MIN", triggered=False, score_contribution=0.0, reason="Check skipped")


# ─── Rule 3: Velocity 1 hour ──────────────────────────────────────────────────
def _check_velocity_1hr(req: FraudCheckRequest) -> RuleResult:
    try:
        since = datetime.now() - timedelta(hours=1)
        count = _query_count(
            """
            SELECT COUNT(*) FROM transactions
            WHERE sender_vpa = :vpa AND created_at >= :since
            AND status NOT IN ('FAILED', 'BLOCKED')
            """,
            {"vpa": req.sender_vpa, "since": since},
        )
        triggered = count >= settings.FRAUD_VELOCITY_1HR_LIMIT
        return RuleResult(
            rule_code="RULE_VELOCITY_1HR",
            triggered=triggered,
            score_contribution=0.30 if triggered else 0.0,
            reason=(
                f"{count} transactions in last hour (limit: {settings.FRAUD_VELOCITY_1HR_LIMIT})"
                if triggered else "Normal hourly velocity"
            ),
        )
    except Exception as e:
        logger.warning("Velocity 1hr check failed: %s", e)
        return RuleResult(rule_code="RULE_VELOCITY_1HR", triggered=False, score_contribution=0.0, reason="Check skipped")


# ─── Rule 4: Daily amount limit ───────────────────────────────────────────────
def _check_daily_amount_limit(req: FraudCheckRequest) -> RuleResult:
    try:
        start_of_day = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        total_today = _query_sum(
            """
            SELECT COALESCE(SUM(amount), 0) FROM transactions
            WHERE sender_vpa = :vpa AND created_at >= :since
            AND status NOT IN ('FAILED', 'BLOCKED')
            """,
            {"vpa": req.sender_vpa, "since": start_of_day},
        )
        new_total = total_today + float(req.amount)
        triggered = new_total > settings.FRAUD_DAILY_AMOUNT_LIMIT
        return RuleResult(
            rule_code="RULE_DAILY_LIMIT",
            triggered=triggered,
            score_contribution=0.45 if triggered else 0.0,
            reason=(
                f"Daily total Rs{new_total:.0f} would exceed limit Rs{settings.FRAUD_DAILY_AMOUNT_LIMIT:.0f}"
                if triggered else "Within daily limit"
            ),
        )
    except Exception as e:
        logger.warning("Daily limit check failed: %s", e)
        return RuleResult(rule_code="RULE_DAILY_LIMIT", triggered=False, score_contribution=0.0, reason="Check skipped")


# ─── Rule 5: Odd hours (1 AM – 4 AM) ─────────────────────────────────────────
def _check_odd_hours(req: FraudCheckRequest) -> RuleResult:
    hour = datetime.now().hour
    triggered = settings.FRAUD_ODD_HOURS_START <= hour < settings.FRAUD_ODD_HOURS_END
    return RuleResult(
        rule_code="RULE_ODD_HOURS",
        triggered=triggered,
        score_contribution=0.20 if triggered else 0.0,
        reason=(
            f"Transaction at {hour}:00 (odd hours: {settings.FRAUD_ODD_HOURS_START} AM - {settings.FRAUD_ODD_HOURS_END} AM)"
            if triggered else "Normal business hours"
        ),
    )


# ─── Rule 6: New / unknown device ─────────────────────────────────────────────
def _check_new_device(req: FraudCheckRequest) -> RuleResult:
    if not req.device_id or not req.device_id.strip():
        return RuleResult(
            rule_code="RULE_NEW_DEVICE",
            triggered=True,
            score_contribution=0.25,
            reason="No device ID provided — unknown device",
        )
    try:
        count = _query_count(
            """
            SELECT COUNT(*) FROM transactions
            WHERE sender_vpa = :vpa AND device_id = :device_id AND status = 'COMPLETED'
            """,
            {"vpa": req.sender_vpa, "device_id": req.device_id},
        )
        is_new = count == 0
        return RuleResult(
            rule_code="RULE_NEW_DEVICE",
            triggered=is_new,
            score_contribution=0.25 if is_new else 0.0,
            reason=(
                f"Transaction from unrecognized device: {req.device_id}"
                if is_new else "Known device"
            ),
        )
    except Exception as e:
        logger.warning("New device check failed: %s", e)
        return RuleResult(rule_code="RULE_NEW_DEVICE", triggered=False, score_contribution=0.0, reason="Check skipped")


# ─── Rule 7: Suspicious round amount ─────────────────────────────────────────
def _check_round_amount(req: FraudCheckRequest) -> RuleResult:
    amount = float(req.amount)
    is_round = amount % 1000 == 0 and amount >= settings.FRAUD_ROUND_AMOUNT_THRESHOLD
    return RuleResult(
        rule_code="RULE_ROUND_AMOUNT",
        triggered=is_round,
        score_contribution=0.15 if is_round else 0.0,
        reason=(
            f"Suspicious round amount Rs{amount:.0f}"
            if is_round else "Non-round amount"
        ),
    )


# ─── Rule 8: New receiver VPA ─────────────────────────────────────────────────
def _check_new_receiver_vpa(req: FraudCheckRequest) -> RuleResult:
    try:
        count = _query_count(
            """
            SELECT COUNT(*) FROM transactions
            WHERE sender_vpa = :sender AND receiver_vpa = :receiver AND status = 'COMPLETED'
            """,
            {"sender": req.sender_vpa, "receiver": req.receiver_vpa},
        )
        is_new = count == 0
        return RuleResult(
            rule_code="RULE_NEW_RECEIVER",
            triggered=is_new,
            score_contribution=0.15 if is_new else 0.0,
            reason=(
                f"First transaction to VPA: {req.receiver_vpa}"
                if is_new else "Known receiver VPA"
            ),
        )
    except Exception as e:
        logger.warning("New receiver check failed: %s", e)
        return RuleResult(rule_code="RULE_NEW_RECEIVER", triggered=False, score_contribution=0.0, reason="Check skipped")


# ─── Rule 9: Multiple new VPAs in 24 hours ────────────────────────────────────
def _check_multiple_new_vpas(req: FraudCheckRequest) -> RuleResult:
    try:
        since = datetime.now() - timedelta(hours=24)
        count = _query_count(
            """
            SELECT COUNT(DISTINCT receiver_vpa) FROM transactions
            WHERE sender_vpa = :vpa AND created_at >= :since
            """,
            {"vpa": req.sender_vpa, "since": since},
        )
        triggered = count >= settings.FRAUD_NEW_VPA_DAILY_LIMIT
        return RuleResult(
            rule_code="RULE_MULTIPLE_NEW_VPAS",
            triggered=triggered,
            score_contribution=0.30 if triggered else 0.0,
            reason=(
                f"Paid {count} different VPAs in 24 hours (limit: {settings.FRAUD_NEW_VPA_DAILY_LIMIT})"
                if triggered else "Normal receiver pattern"
            ),
        )
    except Exception as e:
        logger.warning("Multiple VPA check failed: %s", e)
        return RuleResult(rule_code="RULE_MULTIPLE_NEW_VPAS", triggered=False, score_contribution=0.0, reason="Check skipped")


# ─── Rule 10: First high-value transaction ────────────────────────────────────
def _check_first_time_high_amount(req: FraudCheckRequest) -> RuleResult:
    try:
        amount = float(req.amount)
        is_high = amount > settings.FRAUD_HIGH_AMOUNT_THRESHOLD
        if not is_high:
            return RuleResult(
                rule_code="RULE_FIRST_HIGH_VALUE",
                triggered=False,
                score_contribution=0.0,
                reason="Amount below high-value threshold",
            )
        total_history = _query_count(
            "SELECT COUNT(*) FROM transactions WHERE sender_vpa = :vpa",
            {"vpa": req.sender_vpa},
        )
        is_new_sender = total_history <= 1
        triggered = is_high and is_new_sender
        return RuleResult(
            rule_code="RULE_FIRST_HIGH_VALUE",
            triggered=triggered,
            score_contribution=0.40 if triggered else 0.0,
            reason=(
                f"High-value Rs{amount:.0f} as first/second transaction"
                if triggered else "Established sender"
            ),
        )
    except Exception as e:
        logger.warning("First high value check failed: %s", e)
        return RuleResult(rule_code="RULE_FIRST_HIGH_VALUE", triggered=False, score_contribution=0.0, reason="Check skipped")
