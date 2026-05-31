import logging
from typing import List

from app.config import settings

logger = logging.getLogger(__name__)


def _get_documents():
    """
    Returns all RBI/NPCI knowledge documents — same content as KnowledgeBaseService.java.
    Organised into 3 categories: fraud_detection, customer_liability, next_steps.
    """
    from langchain_core.documents import Document
    return [
        # ── CATEGORY 1: fraud_detection ──────────────────────────────────────
        Document(
            page_content="""
RBI Master Direction on Fraud Risk Management, July 2024 (RBI/DOS/2024-25/118):
Banks must implement enhanced due diligence for UPI transactions above Rs 50,000.
Transactions exceeding Rs 1,00,000 in a single instance require additional factor
of authentication beyond UPI PIN. Any single transaction above Rs 2,00,000 must
be flagged for mandatory review by the bank's fraud monitoring team within 4 hours
of initiation. Banks must maintain real-time fraud scoring for all digital payment
transactions and block transactions with fraud scores above 0.7 automatically.
Transactions with scores between 0.4 and 0.7 must be flagged for review within
24 hours as per the UPI operating guidelines.
""",
            metadata={"source": "RBI Master Direction Fraud 2024", "category": "fraud_detection", "rule": "high_amount",
                      "url": "https://rbidocs.rbi.org.in/rdocs/notification/PDFs/118MDE97B8ED9A09B4B21BE7FDDE5F836CD09.PDF"},
        ),
        Document(
            page_content="""
RBI Master Direction on Fraud Risk Management, July 2024, Clause 8.3:
Banks must implement Early Warning System (EWS) to detect Red-Flagged Accounts (RFA).
An account must be flagged as RFA when it shows one or more Early Warning Signals
including: (a) multiple transactions to new beneficiaries within a short time window,
(b) transaction velocity exceeding 3 payments in 5 minutes indicating possible
automated fraud, (c) daily transaction count exceeding 10 from a single UPI VPA,
(d) total daily outflow exceeding Rs 2,00,000 from a single account.
Banks must report RFA accounts to CRILC within 7 days of identification.
""",
            metadata={"source": "RBI Master Direction Fraud 2024", "category": "fraud_detection", "rule": "velocity",
                      "url": "https://rbidocs.rbi.org.in/rdocs/notification/PDFs/118MDE97B8ED9A09B4B21BE7FDDE5F836CD09.PDF"},
        ),
        Document(
            page_content="""
RBI Master Direction on Fraud Risk Management, July 2024, Clause 8.5:
Account takeover fraud through SIM swap and new device registration is a primary
UPI fraud vector. Banks must implement device fingerprinting for all UPI transactions.
A transaction initiated from a device not previously associated with the account
carries a high fraud risk score. Banks must send immediate SMS and email alerts
to the registered mobile number when a UPI transaction is initiated from a new device.
For high-value transactions (above Rs 10,000) from new devices, banks must implement
a mandatory cooling period of up to 4 hours. New device registration combined with
immediate high-value transactions to new beneficiaries is an established account
takeover pattern that must trigger automatic BLOCK recommendation.
""",
            metadata={"source": "RBI Master Direction Fraud 2024", "category": "fraud_detection", "rule": "new_device",
                      "url": "https://rbidocs.rbi.org.in/rdocs/notification/PDFs/118MDE97B8ED9A09B4B21BE7FDDE5F836CD09.PDF"},
        ),
        Document(
            page_content="""
RBI Master Direction on Digital Payment Security Controls, 2021:
Regulated entities must monitor UPI transactions 24x7 including weekends and holidays.
Transaction control mechanisms must cap daily outflows and block transactions when
limits are breached. Device binding must be implemented through combination of hardware,
software and service information. When a new device is registered, the user must be
notified on multiple channels: registered mobile number, email and optionally phone call.
UPI transactions between 1 AM and 4 AM carry statistically higher fraud rates
and must be subject to additional scrutiny by the fraud monitoring system.
""",
            metadata={"source": "RBI Digital Payment Security Controls 2021", "category": "fraud_detection", "rule": "new_device,odd_hours",
                      "url": "https://rbidocs.rbi.org.in/rdocs/notification/PDFs/MD7493544C24B5FC47D0AB12798C61CDB56F.PDF"},
        ),
        Document(
            page_content="""
RBI Master Direction on Digital Payment Security Controls, 2021, Section 71-72:
Banks must set transaction limits at individual, daily, weekly and monthly levels.
For UPI specifically, NPCI sets the standard daily limit at Rs 1,00,000 for P2P
transactions and Rs 2,00,000 for P2M transactions. Any transaction that would cause
the daily total to exceed these limits must be blocked and the customer notified
immediately with instructions on how to contest if the block is incorrect.
""",
            metadata={"source": "RBI Digital Payment Security Controls 2021", "category": "fraud_detection", "rule": "daily_limit",
                      "url": "https://rbidocs.rbi.org.in/rdocs/notification/PDFs/MD7493544C24B5FC47D0AB12798C61CDB56F.PDF"},
        ),
        Document(
            page_content="""
NPCI UPI Operating Circular OC-190/2023-24, March 2024:
All UPI member banks and TPAPs must display a mandatory warning when a user attempts
to pay a VPA for the first time. For first-time payments above Rs 2,000, a 4-hour
cooling period is recommended by NPCI as a fraud prevention measure. Multiple
first-time payments to different VPAs within 24 hours is a strong indicator of
account takeover and must trigger an automatic alert.
""",
            metadata={"source": "NPCI UPI OC-190 2024", "category": "fraud_detection", "rule": "new_receiver,multiple_new_vpas",
                      "url": "https://www.npci.org.in/PDF/npci/upi/circular/2024/UPI-OC-190-FY-23-24-Reiteration-of-compliance-to-OC-163-OC-163A-and-OC-100.pdf"},
        ),
        Document(
            page_content="""
NPCI UPI Operating Circular OC-190/2023-24 and RBI Fraud Guidelines:
Round-number UPI transactions such as exactly Rs 10,000, Rs 50,000 or Rs 1,00,000
sent to new beneficiaries are a known indicator of money laundering and structuring
fraud. The combination of round amount, new receiver VPA, and new device is the
highest-risk pattern associated with mule account payments.
""",
            metadata={"source": "NPCI UPI OC-190 2024 and RBI Fraud Guidelines", "category": "fraud_detection", "rule": "round_amount",
                      "url": "https://www.npci.org.in/PDF/npci/upi/circular/2024/UPI-OC-190-FY-23-24-Reiteration-of-compliance-to-OC-163-OC-163A-and-OC-100.pdf"},
        ),

        # ── CATEGORY 2: customer_liability ────────────────────────────────────
        Document(
            page_content="""
RBI Customer Protection Circular, July 6 2017 (DBR.No.Leg.BC.78/09.07.005/2017-18):
Customer liability for unauthorized electronic banking transactions including UPI fraud
is determined by the speed of reporting. Zero liability applies when: the fraud is due
to negligence by the bank or a third-party breach with no customer fault and the
customer reports within 3 working days of receiving bank communication about the fraud.
Limited liability applies when the customer reports within 4 to 7 working days —
the maximum liability is Rs 5,000 for accounts with basic savings features or
Rs 10,000 for other accounts. The bank must credit the lost amount to the customer's
account within 10 working days of receiving the complaint.
""",
            metadata={"source": "RBI Customer Protection Circular 2017", "category": "customer_liability", "rule": "zero_liability",
                      "url": "https://rbidocs.rbi.org.in/rdocs/notification/PDFs/NOTI15D620D2C4D2CA4A33AABC928CA6204B19.PDF"},
        ),
        Document(
            page_content="""
RBI Customer Protection Circular, July 6 2017, Section 6-8:
Banks are mandated to register customers for SMS and email alerts for all electronic
transactions. Banks must provide customers a 24x7 facility to report unauthorized
transactions. Upon receiving a fraud complaint, banks must acknowledge it immediately.
The bank bears full liability if it fails to implement the mandatory SMS/email
notification system. For UPI fraud specifically, the bank must reverse the transaction
and credit the customer within 10 working days, pending investigation.
""",
            metadata={"source": "RBI Customer Protection Circular 2017", "category": "customer_liability", "rule": "bank_obligations",
                      "url": "https://rbidocs.rbi.org.in/rdocs/notification/PDFs/NOTI15D620D2C4D2CA4A33AABC928CA6204B19.PDF"},
        ),
        Document(
            page_content="""
RBI Integrated Ombudsman Scheme 2021 (Notification November 12 2021):
If a UPI fraud complaint is not resolved by the bank within 30 days, or if the
customer is not satisfied with the bank's resolution, they can escalate to the
RBI Integrated Ombudsman. The complaint must be filed at https://cms.rbi.org.in.
The Ombudsman can award compensation up to Rs 20 lakh for the disputed amount and
an additional Rs 1 lakh for loss of time and expenses. The scheme is free for customers.
""",
            metadata={"source": "RBI Integrated Ombudsman Scheme 2021", "category": "customer_liability", "rule": "escalation",
                      "url": "https://rbidocs.rbi.org.in/rdocs/content/pdfs/RBIOS2021_amendments05082022.pdf"},
        ),

        # ── CATEGORY 3: next_steps ────────────────────────────────────────────
        Document(
            page_content="""
NPCI UPI Operating Circular OC-184/2023-24 — UPI Chargeback Rules and Procedures:
Immediate steps when a fraudulent UPI transaction is detected:
Step 1: Call 1930 (National Cybercrime Helpline) immediately to report the fraud.
Calling within the first 30 minutes dramatically increases the chance of fund recovery.
Step 2: File a complaint on cybercrime.gov.in. Get a complaint reference number.
Step 3: Contact your bank immediately to raise a chargeback/dispute.
Step 4: The bank must raise a chargeback with NPCI within 1 business day.
""",
            metadata={"source": "NPCI UPI OC-184 2023", "category": "next_steps", "rule": "immediate_action",
                      "url": "https://www.npci.org.in/PDF/npci/upi/circular/2023/UPI-OC-No-184-FY-23-24-Modification-in-UPI-Chargeback-Rules-and-Procedures.pdf"},
        ),
        Document(
            page_content="""
NPCI UPI Operating Circular OC-198/2024-25 — Revision of Disputes TAT:
UPI fraud dispute resolution timelines: Bank must acknowledge within 24 hours.
Bank must raise chargeback with NPCI within 1 business day.
Total maximum resolution time: 15 business days. If the beneficiary bank does not
respond within the TAT, the chargeback is deemed automatically accepted under
OC-198 rules, and the disputed amount must be credited back to the complainant.
""",
            metadata={"source": "NPCI UPI OC-198 2024", "category": "next_steps", "rule": "dispute_timeline",
                      "url": "https://www.npci.org.in/PDF/npci/upi/circular/2024/UPI-OC-No-198-FY-24-25-Revision-of-Disputes-TAT.pdf"},
        ),
        Document(
            page_content="""
NPCI UPI Operating Circular OC-213/2024-25 — Auto Acceptance of Chargeback:
Under OC-213, NPCI has introduced automated chargeback processing for UPI fraud cases.
When a fraud chargeback is raised and the beneficiary bank does not respond within TAT,
the chargeback is automatically accepted and funds are reversed. For customers this means
if your bank raises a timely chargeback, your money will be automatically credited
back within 15 business days without requiring further follow-up.
""",
            metadata={"source": "NPCI UPI OC-213 2025", "category": "next_steps", "rule": "auto_chargeback",
                      "url": "https://www.npci.org.in/PDF/npci/upi/circular/2025/UPI-OC-No-213-FY-2024-25-Auto-Acceptance-Rejection-of-Chargeback.pdf"},
        ),
        Document(
            page_content="""
RBI Integrated Ombudsman Scheme 2021 — How to Escalate When Bank Fails to Resolve:
If the bank has not resolved your UPI fraud complaint within 30 days, escalate at
https://cms.rbi.org.in (RBI Complaint Management System). The service is free.
The Ombudsman can award up to Rs 20 lakh as compensation for the fraud amount and
Rs 1 lakh additionally for mental harassment and loss of time. The bank must comply
with the Ombudsman's award within 30 days. Non-compliance is a violation of RBI regulations.
""",
            metadata={"source": "RBI Integrated Ombudsman Scheme 2021", "category": "next_steps", "rule": "ombudsman_escalation",
                      "url": "https://rbidocs.rbi.org.in/rdocs/content/pdfs/RBIOS2021_amendments05082022.pdf"},
        ),
        Document(
            page_content="""
National Cyber Crime Reporting Portal (MHA, Government of India):
For any UPI fraud, file a complaint at https://cybercrime.gov.in or call 1930 (24x7).
The complaint reference number from cybercrime.gov.in strengthens the chargeback case.
Banks are required under RBI Master Direction 2024 to file a complaint with law
enforcement agencies within 7 days of confirming a fraud. Keep all transaction
screenshots, SMS alerts, and complaint reference numbers safely as evidence.
""",
            metadata={"source": "National Cyber Crime Portal and RBI Advisory", "category": "next_steps", "rule": "fir_reporting",
                      "url": "https://cybercrime.gov.in"},
        ),
    ]


def ingest_knowledge_base():
    """
    Idempotent ingestion — checks vector_store count before ingesting.
    Mirrors KnowledgeBaseService.run() startup logic.
    """
    from sqlalchemy import text
    from app.database import sync_engine

    try:
        with sync_engine.connect() as conn:
            result = conn.execute(text("SELECT COUNT(*) FROM vector_store"))
            count = result.scalar() or 0

        if count > 0:
            logger.info("Knowledge base already has %d chunks. Skipping ingestion.", count)
            return

        logger.info("Starting knowledge base ingestion...")
        import time
        start = time.time()

        from langchain_google_genai import GoogleGenerativeAIEmbeddings
        from langchain_postgres import PGVector
        from langchain.text_splitter import RecursiveCharacterTextSplitter

        embeddings = GoogleGenerativeAIEmbeddings(
            model=settings.GEMINI_EMBEDDING_MODEL,
            google_api_key=settings.GEMINI_API_KEY,
            task_type="retrieval_document",
        )

        store = PGVector(
            embeddings=embeddings,
            collection_name="vector_store",
            connection=settings.DATABASE_URL_SYNC,
            use_jsonb=True,
        )

        docs = _get_documents()

        # Mirrors TokenTextSplitter(400, 350, 50) — chunk by chars approx
        splitter = RecursiveCharacterTextSplitter(
            chunk_size=1600,  # ~400 tokens at ~4 chars/token
            chunk_overlap=350,

            separators=[". ", " ", ","],
        )
        chunks = splitter.split_documents(docs)

        store.add_documents(chunks)

        elapsed = time.time() - start
        logger.info(
            "Knowledge base ingestion complete: %d source docs → %d chunks in %.1fs",
            len(docs), len(chunks), elapsed,
        )

    except Exception as e:
        logger.warning(
            "Knowledge base ingestion failed — fraud explanations will use "
            "built-in guidelines. Error: %s", e,
        )
