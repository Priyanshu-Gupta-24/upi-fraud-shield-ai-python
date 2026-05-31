import logging
from dataclasses import dataclass
from typing import List

from app.config import settings
from app.schemas.fraud import FraudCheckRequest, RuleResult

logger = logging.getLogger(__name__)

# Lazy-loaded vector store — initialised once on first use
_vector_store = None


def _get_vector_store():
    global _vector_store
    if _vector_store is not None:
        return _vector_store
    try:
        from langchain_google_genai import GoogleGenerativeAIEmbeddings
        from langchain_postgres import PGVector
        embeddings = GoogleGenerativeAIEmbeddings(
            model=settings.GEMINI_EMBEDDING_MODEL,
            google_api_key=settings.GEMINI_API_KEY,
            task_type="retrieval_query",
        )
        _vector_store = PGVector(
            embeddings=embeddings,
            collection_name="vector_store",
            connection=settings.DATABASE_URL_SYNC,
            use_jsonb=True,
        )
        logger.info("pgvector store initialised")
    except Exception as e:
        logger.warning("Could not initialise vector store: %s", e)
        _vector_store = None
    return _vector_store


@dataclass
class RagContext:
    """Mirrors RagService.RagContext record in Java."""
    fraud_detection_guidelines: str
    customer_liability_guidelines: str
    next_steps_guidelines: str


def _get_fallback(category: str) -> str:
    return {
        "fraud_detection": (
            "RBI guidelines require banks to flag high-value UPI transactions above Rs 50,000, "
            "velocity patterns exceeding 3 transactions in 5 minutes, and transactions from "
            "unregistered devices as per RBI Master Direction on Fraud Risk Management 2024."
        ),
        "customer_liability": (
            "Under RBI Customer Protection Circular 2017, you have zero liability for "
            "unauthorized UPI transactions if reported within 3 working days. "
            "The bank must credit the disputed amount within 10 working days of your complaint."
        ),
        "next_steps": (
            "Immediately call 1930 (National Cybercrime Helpline) and file a complaint at "
            "cybercrime.gov.in. Contact your bank to raise a UPI chargeback. "
            "If unresolved in 30 days, escalate to RBI Ombudsman at cms.rbi.org.in."
        ),
    }.get(category, "")


def _retrieve(query: str, category: str, k: int) -> str:
    """
    Similarity search filtered by metadata category.
    Mirrors RagService.retrieve() — falls back gracefully.
    """
    store = _get_vector_store()
    if not store:
        return _get_fallback(category)
    try:
        docs = store.similarity_search(query, k=k)
        # Filter by category metadata (mirrors Spring AI filter expression)
        filtered = [
            d for d in docs
            if d.metadata.get("category") == category
        ]
        if not filtered:
            return _get_fallback(category)
        return "\n\n".join(d.page_content for d in filtered)
    except Exception as e:
        logger.warning("RAG retrieval failed for category '%s': %s", category, e)
        return _get_fallback(category)


def _build_fraud_detection_query(req: FraudCheckRequest, rules: List[RuleResult]) -> str:
    parts = [
        f"UPI fraud transaction detection rule amount {req.amount} rupees "
        f"type {req.transaction_type} "
    ]
    rule_terms = {
        "RULE_HIGH_AMOUNT": "high value transaction threshold enhanced due diligence ",
        "RULE_VELOCITY_5MIN": "velocity attack multiple transactions 5 minutes ",
        "RULE_VELOCITY_1HR": "hourly transaction velocity limit ",
        "RULE_DAILY_LIMIT": "daily transaction limit exceeded UPI ",
        "RULE_ODD_HOURS": "odd hours late night fraud suspicious time ",
        "RULE_NEW_DEVICE": "new unregistered device account takeover SIM swap ",
        "RULE_ROUND_AMOUNT": "round amount money laundering structuring ",
        "RULE_NEW_RECEIVER": "new payee first time payment cooling period ",
        "RULE_MULTIPLE_NEW_VPAS": "multiple new payees 24 hours account compromise mule ",
        "RULE_FIRST_HIGH_VALUE": "first transaction high value new account fraud ",
    }
    for r in rules:
        parts.append(rule_terms.get(r.rule_code, ""))
    return "".join(parts).strip()


def _build_liability_query(recommendation: str) -> str:
    return {
        "BLOCK": "zero liability unauthorized UPI transaction customer rights reporting 3 days bank obligation refund",
        "FLAG": "limited liability suspicious transaction customer protection unauthorized electronic banking",
    }.get(recommendation, "customer protection UPI transaction rights bank liability")


def _build_next_steps_query(recommendation: str) -> str:
    return {
        "BLOCK": "1930 cybercrime.gov.in FIR chargeback dispute steps after UPI fraud blocked transaction",
        "FLAG": "dispute resolution chargeback NPCI bank complaint steps flagged transaction",
    }.get(recommendation, "UPI dispute resolution steps bank complaint")


def retrieve_context(
    request: FraudCheckRequest,
    triggered_rules: List[RuleResult],
    recommendation: str,
) -> RagContext:
    """
    Performs THREE separate retrievals — one per category.
    Mirrors RagService.retrieveContext() exactly.
    """
    top_k = settings.FRAUD_RAG_TOP_K

    fraud_query = _build_fraud_detection_query(request, triggered_rules)
    liability_query = _build_liability_query(recommendation)
    next_steps_query = _build_next_steps_query(recommendation)

    fraud_guidelines = _retrieve(fraud_query, "fraud_detection", top_k)
    liability_guidelines = _retrieve(liability_query, "customer_liability", 2)
    next_steps_guidelines = _retrieve(next_steps_query, "next_steps", top_k)

    logger.debug(
        "RAG retrieval for txn %s: fraud=%d chars, liability=%d chars, nextSteps=%d chars",
        request.transaction_ref,
        len(fraud_guidelines),
        len(liability_guidelines),
        len(next_steps_guidelines),
    )

    return RagContext(
        fraud_detection_guidelines=fraud_guidelines,
        customer_liability_guidelines=liability_guidelines,
        next_steps_guidelines=next_steps_guidelines,
    )
