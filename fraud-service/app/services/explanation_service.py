import logging
from typing import List

from app.config import settings
from app.schemas.fraud import FraudCheckRequest, RuleResult
from app.services.rag_service import RagContext

logger = logging.getLogger(__name__)

# Lazy-loaded LLM
_llm = None


def _get_llm():
    global _llm
    if _llm is not None:
        return _llm
    try:
        from langchain_google_genai import ChatGoogleGenerativeAI
        _llm = ChatGoogleGenerativeAI(
            model=settings.GEMINI_CHAT_MODEL,
            google_api_key=settings.GEMINI_API_KEY,
            temperature=settings.GEMINI_TEMPERATURE,
            max_retries=3,
        )
        logger.info("Gemini LLM initialised: %s", settings.GEMINI_CHAT_MODEL)
    except Exception as e:
        logger.warning("Could not initialise Gemini: %s", e)
        _llm = None
    return _llm


def generate_explanation(
    request: FraudCheckRequest,
    triggered_rules: List[RuleResult],
    fraud_score: float,
    recommendation: str,
    rag_context: RagContext,
) -> str:
    """
    Main entry point — tries Gemini first, falls back to rule-based text.
    Mirrors ExplanationService.generateExplanation() exactly.
    """
    try:
        prompt = _build_prompt(request, triggered_rules, fraud_score, recommendation, rag_context)
        llm = _get_llm()
        if llm is None:
            raise RuntimeError("LLM not available")

        logger.debug("Calling Gemini for txn: %s", request.transaction_ref)
        response = llm.invoke(prompt)
        explanation = response.content if hasattr(response, "content") else str(response)

        if explanation:
            logger.info(
                "Gemini explanation generated for txn: %s (%d chars)",
                request.transaction_ref, len(explanation),
            )
        return explanation.strip()

    except Exception as e:
        logger.warning(
            "Gemini unavailable for [%s] — using rule-based fallback. Error: %s",
            request.transaction_ref, e,
        )
        return _build_fallback_explanation(request, triggered_rules, fraud_score, recommendation, rag_context)


def _build_prompt(
    req: FraudCheckRequest,
    rules: List[RuleResult],
    score: float,
    recommendation: str,
    ctx: RagContext,
) -> str:
    action_word = {
        "BLOCK": "BLOCKED (transaction declined)",
        "FLAG": "FLAGGED FOR REVIEW (transaction allowed but marked suspicious)",
    }.get(recommendation, "ALLOWED (transaction passed fraud checks)")

    rules_text = "\n".join(f"- {r.rule_code}: {r.reason}" for r in rules)

    fraud_section = (
        f"\nRELEVANT RBI/NPCI FRAUD DETECTION GUIDELINES:\n{ctx.fraud_detection_guidelines}"
        if ctx.fraud_detection_guidelines.strip() else ""
    )
    liability_section = (
        f"\nCUSTOMER RIGHTS GUIDELINES:\n{ctx.customer_liability_guidelines}"
        if ctx.customer_liability_guidelines.strip() else ""
    )
    next_steps_section = (
        f"\nNEXT STEPS GUIDELINES:\n{ctx.next_steps_guidelines}"
        if ctx.next_steps_guidelines.strip() else ""
    )

    return (
        f"You are a UPI fraud detection analyst at an Indian bank.\n"
        f"A transaction has been {action_word} with a fraud score of {score * 100:.0f}%.\n"
        f"Write a customer-facing explanation in EXACTLY 3 labelled sections.\n"
        f"Rules: be specific, cite actual RBI/NPCI circulars, plain English,\n"
        f"2-3 sentences per section, no bullet points inside sections.\n\n"
        f"TRANSACTION:\n"
        f"Ref: {req.transaction_ref} | Amount: Rs {float(req.amount):.2f} | "
        f"From: {req.sender_vpa} | To: {req.receiver_vpa}\n"
        f"Type: {req.transaction_type} | Device: {req.device_id or 'unknown'} | "
        f"Location: {req.location or 'unknown'}\n\n"
        f"FRAUD RULES TRIGGERED:\n{rules_text}\n"
        f"{fraud_section}{liability_section}{next_steps_section}\n\n"
        f"Write EXACTLY in this format (keep the labels):\n\n"
        f"WHY FLAGGED: [2-3 sentences — specific fraud signals citing the RBI/NPCI rule or circular]\n\n"
        f"YOUR RIGHTS: [2-3 sentences — customer liability, zero-liability window, bank's obligation timeline]\n\n"
        f"WHAT TO DO NOW: [2-3 sentences — call 1930, cybercrime.gov.in, bank chargeback, cms.rbi.org.in if needed]"
    )


def _build_fallback_explanation(
    req: FraudCheckRequest,
    rules: List[RuleResult],
    score: float,
    recommendation: str,
    ctx: RagContext,
) -> str:
    """
    Rule-based fallback producing the same 3-section format.
    Mirrors ExplanationService.buildFallbackExplanation() exactly.
    """
    # WHY FLAGGED
    if not rules:
        why_flagged = (
            f"This transaction of Rs {float(req.amount):.0f} was flagged by automated screening "
            f"with a fraud score of {score * 100:.0f}%. No specific rules triggered but the "
            f"overall transaction pattern was considered unusual."
        )
    else:
        primary = rules[0].reason
        extra = (
            " Additionally: " + "; ".join(r.reason for r in rules[1:]) + "."
            if len(rules) > 1 else ""
        )
        action = "blocked" if recommendation == "BLOCK" else "flagged"
        why_flagged = (
            f"This transaction of Rs {float(req.amount):.0f} from {req.sender_vpa} "
            f"to {req.receiver_vpa} was {action} (fraud score {score * 100:.0f}%) "
            f"because: {primary}.{extra}"
        )

    # YOUR RIGHTS
    your_rights = ctx.customer_liability_guidelines.strip() or (
        "Under RBI Customer Protection Circular 2017, you have zero liability for "
        "unauthorized UPI transactions if reported within 3 working days. "
        "The bank must credit the disputed amount within 10 working days."
    )

    # WHAT TO DO NOW
    what_to_do = ctx.next_steps_guidelines.strip() or (
        "Call 1930 (National Cybercrime Helpline, 24x7) immediately and file a "
        "complaint at cybercrime.gov.in. Contact your bank to raise a UPI chargeback "
        "— under NPCI OC-198 the bank must respond within 15 business days. If "
        "unresolved after 30 days, escalate free of charge to the RBI Ombudsman "
        "at cms.rbi.org.in where you can claim up to Rs 20 lakh compensation."
    )

    return (
        f"WHY FLAGGED: {why_flagged}\n\n"
        f"YOUR RIGHTS: {your_rights}\n\n"
        f"WHAT TO DO NOW: {what_to_do}"
    )
