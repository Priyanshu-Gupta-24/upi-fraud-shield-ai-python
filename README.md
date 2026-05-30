# UPI Fraud Shield AI 🛡️

A production-grade **AI-powered UPI fraud detection system** built with Python FastAPI microservices. Detects fraudulent UPI transactions in real-time using a 10-rule deterministic engine, Retrieval-Augmented Generation (RAG) over RBI/NPCI guidelines stored in pgvector, and Google Gemini LLM for structured customer-facing explanations.

---

## Architecture

```
┌─────────────────┐     JWT      ┌──────────────────────┐
│   Angular UI    │ ──────────── │   user-service :8081 │
│  (Frontend)     │              │  Register / Login    │
└─────────────────┘              │  VPA Management      │
                                 └──────────────────────┘
                                           │ Kafka: user-events
                                           ▼
┌─────────────────┐   HTTP POST  ┌──────────────────────┐
│  Client / App   │ ──────────── │ transaction-service  │
│                 │              │       :8082          │
└─────────────────┘              │  Submit & Track UPI  │
                                 └──────────────────────┘
                                           │ HTTP (sync fraud check)
                                           │ Kafka: transaction-created
                                           ▼
                                 ┌──────────────────────┐
                                 │  fraud-service :8083 │
                                 │  10-Rule Engine      │
                                 │  RAG (pgvector)      │
                                 │  Gemini LLM          │
                                 └──────────────────────┘
                                           │ Kafka: fraud-alerts
                                           ▼
                              ┌────────────────────────────┐
                              │       Infrastructure       │
                              │  PostgreSQL + pgvector     │
                              │  Apache Kafka + Zookeeper  │
                              │  Redis   Kafka UI :8090    │
                              └────────────────────────────┘
```

---

## Services

| Service | Port | Responsibility |
|---|---|---|
| **user-service** | 8081 | Registration, JWT auth, VPA management |
| **transaction-service** | 8082 | Submit UPI transactions, track status |
| **fraud-service** | 8083 | Rules engine, RAG, Gemini explanation |
| **Kafka UI** | 8090 | Monitor Kafka topics |

---

## Tech Stack

| Layer | Technology |
|---|---|
| API Framework | FastAPI |
| ORM | SQLAlchemy (async + sync) |
| Database | PostgreSQL 16 + pgvector |
| Messaging | Apache Kafka (aiokafka) |
| AI / LLM | Google Gemini 2.5 Flash |
| Embeddings | Google Generative AI Embeddings |
| Vector Store | pgvector via LangChain |
| Auth | JWT (python-jose) + bcrypt (passlib) |
| HTTP Client | httpx |
| Cache | Redis |
| Containerisation | Docker + Docker Compose |

---

## Fraud Detection Pipeline

Every UPI transaction goes through an 8-step pipeline inside the fraud-service:

1. **Rules Engine** — 10 deterministic rules evaluated in <5ms
2. **Score Calculation** — weighted sum of triggered rules, capped at 1.0
3. **Recommendation** — `ALLOW` (<0.40) / `FLAG` (0.40–0.69) / `BLOCK` (≥0.70)
4. **RAG Retrieval** — 3-category pgvector similarity search (fraud detection / customer liability / next steps) over 14 RBI & NPCI documents
5. **LLM Explanation** — Gemini generates a 3-section customer-facing explanation (WHY FLAGGED / YOUR RIGHTS / WHAT TO DO NOW)
6. **Persist** — FraudAlert saved to PostgreSQL (only for FLAG/BLOCK)
7. **Kafka** — fraud-alerts event published
8. **Response** — returned synchronously to transaction-service

### The 10 Rules

| Rule | Threshold | Score |
|---|---|---|
| High Amount | > ₹50,000 | +0.35 |
| Velocity (5 min) | ≥ 3 transactions | +0.40 |
| Velocity (1 hour) | ≥ 10 transactions | +0.30 |
| Daily Amount Limit | > ₹2,00,000 total | +0.45 |
| Odd Hours | 1 AM – 4 AM | +0.20 |
| New / Unknown Device | First transaction from device | +0.25 |
| Suspicious Round Amount | Round ≥ ₹10,000 | +0.15 |
| New Receiver VPA | First payment to this VPA | +0.15 |
| Multiple New VPAs (24h) | ≥ 3 distinct new VPAs | +0.30 |
| First High-Value Transaction | High amount as 1st/2nd txn | +0.40 |

---

## Project Structure

```
upi-fraud-shield-ai/
├── docker-compose.yml          # Full stack — one command to run
├── .env.example                # Environment variable template
├── user-service/               # Port 8081
│   ├── Dockerfile
│   ├── requirements.txt
│   └── app/
│       ├── main.py
│       ├── core/               # config, database, security, deps
│       ├── models/             # User, UpiVpa SQLAlchemy models
│       ├── schemas/            # Pydantic request/response DTOs
│       ├── routers/            # auth, users endpoints
│       ├── services/           # user_service business logic
│       └── kafka/              # user-events producer
├── transaction-service/        # Port 8082
│   ├── Dockerfile
│   ├── requirements.txt
│   └── app/
│       ├── main.py
│       ├── config.py
│       ├── database.py
│       ├── exceptions.py
│       ├── models/             # Transaction entity
│       ├── schemas/            # DTOs
│       ├── routers/            # /api/transactions endpoints
│       ├── services/           # 6-step transaction pipeline
│       ├── clients/            # fraud-service HTTP client + fallback
│       ├── security/           # JWT filter + role guards
│       └── kafka/              # transaction-created events
└── fraud-service/              # Port 8083
    ├── Dockerfile
    ├── requirements.txt
    └── app/
        ├── main.py
        ├── config.py
        ├── database.py
        ├── models/             # FraudAlert entity
        ├── schemas/            # DTOs
        ├── routers/            # /api/fraud endpoints
        ├── rules/              # 10-rule fraud engine
        ├── services/           # RAG, Gemini, knowledge base, orchestrator
        └── kafka/              # fraud-alerts publisher
```

---

## Quick Start

### Prerequisites

- Docker & Docker Compose
- Google Gemini API key ([get one free](https://aistudio.google.com/app/apikey))

### 1. Clone the repository

```bash
git clone https://github.com/Priyanshu-Gupta-24/upi-fraud-shield-ai-python.git
cd upi-fraud-shield-ai-python
```

### 2. Configure environment

```bash
cp .env.example .env
```

Edit `.env` and set:

```env
JWT_SECRET=your-minimum-256-bit-secret-key-here
GEMINI_API_KEY=your-gemini-api-key-here
```

### 3. Start everything

```bash
docker-compose up --build
```

All services start in the correct order (Postgres → Kafka → fraud-service → transaction-service → user-service). The fraud-service automatically ingests RBI/NPCI documents into pgvector on first boot.

### 4. Verify services are running

```bash
curl http://localhost:8081/api/auth/health
curl http://localhost:8082/api/transactions/health
curl http://localhost:8083/api/fraud/health
```

---

## API Reference

### User Service — `/api/auth` & `/api/users`

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| POST | `/api/auth/register` | ❌ | Register new user |
| POST | `/api/auth/login` | ❌ | Login, get JWT |
| GET | `/api/auth/health` | ❌ | Health check |
| GET | `/api/users/me` | ✅ | Get own profile |
| GET | `/api/users/{id}` | ✅ | Get user by ID |
| PUT | `/api/users/{id}` | ✅ | Update profile |
| POST | `/api/users/{id}/change-password` | ✅ | Change password |
| GET | `/api/users/{id}/vpas` | ✅ | List VPAs |
| POST | `/api/users/{id}/vpas` | ✅ | Add VPA |
| PUT | `/api/users/{id}/vpas/{vpa_id}/primary` | ✅ | Set primary VPA |
| PATCH | `/api/users/{id}/vpas/{vpa_id}/block` | ✅ | Block VPA |
| GET | `/api/users` | 🔐 ADMIN | List all users |
| PATCH | `/api/users/{id}/status` | 🔐 ADMIN | Change user status |

### Transaction Service — `/api/transactions`

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| POST | `/api/transactions` | ✅ | Submit UPI transaction |
| GET | `/api/transactions/{id}` | ✅ | Get transaction + fraud explanation |
| GET | `/api/transactions/ref/{ref}` | ✅ | Get by reference number |
| GET | `/api/transactions/user/{user_id}` | ✅ | All transactions for user |
| GET | `/api/transactions/user/{user_id}/recent` | ✅ | Recent N transactions |
| GET | `/api/transactions/fraudulent` | 🔐 ADMIN/ANALYST | All fraud-flagged |
| GET | `/api/transactions/status/{status}` | 🔐 ADMIN/ANALYST | Filter by status |
| GET | `/api/transactions/health` | ❌ | Health check |

### Fraud Service — `/api/fraud`

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| POST | `/api/fraud/check` | ❌ | Run full fraud analysis |
| GET | `/api/fraud/alerts` | ❌ | All fraud alerts |
| GET | `/api/fraud/alerts/open` | ❌ | Unreviewed alerts |
| PATCH | `/api/fraud/alerts/{id}/status` | ❌ | Update alert status |
| GET | `/api/fraud/health` | ❌ | Health check |

---

## Example Usage

### Register & Login

```bash
# Register
curl -X POST http://localhost:8081/api/auth/register \
  -H "Content-Type: application/json" \
  -d '{
    "username": "priyanshu",
    "email": "priyanshu@example.com",
    "password": "secret123",
    "full_name": "Priyanshu Gupta",
    "phone_number": "9876543210",
    "device_id": "device-001"
  }'

# Login — copy the token from response
curl -X POST http://localhost:8081/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"usernameOrEmail": "priyanshu", "password": "secret123"}'
```

### Submit a Transaction

```bash
curl -X POST http://localhost:8082/api/transactions \
  -H "Authorization: Bearer <your-token>" \
  -H "Content-Type: application/json" \
  -d '{
    "user_id": "<your-user-id>",
    "sender_vpa": "priyanshu@okaxis",
    "receiver_vpa": "merchant@upi",
    "amount": 1500.00,
    "transaction_type": "P2P",
    "device_id": "device-001",
    "description": "Lunch payment"
  }'
```

The response includes `status`, `fraud_score`, `is_fraud`, and a full `fraud_explanation` with RBI/NPCI citations.

---

## Kafka Topics

| Topic | Producer | Description |
|---|---|---|
| `user-events` | user-service | USER_REGISTERED, USER_LOGGED_IN, USER_LOCKED, VPA_ADDED, etc. |
| `transaction-created` | transaction-service | TRANSACTION_CREATED, COMPLETED, FLAGGED, BLOCKED, FAILED |
| `fraud-alerts` | fraud-service | FRAUD_ALERT for every flagged/blocked transaction |

Monitor all topics live at **http://localhost:8090** (Kafka UI).

---

## Interactive API Docs

FastAPI auto-generates Swagger UI for each service:

- **User Service:** http://localhost:8081/docs
- **Transaction Service:** http://localhost:8082/docs
- **Fraud Service:** http://localhost:8083/docs

---

## Environment Variables

| Variable | Service | Description |
|---|---|---|
| `JWT_SECRET` | user, transaction | HS256 signing secret (min 256 bits) |
| `GEMINI_API_KEY` | fraud | Google Gemini API key |
| `DATABASE_URL` | all | PostgreSQL connection string |
| `KAFKA_BOOTSTRAP_SERVERS` | all | Kafka broker address |
| `FRAUD_HIGH_AMOUNT_THRESHOLD` | fraud | Rule 1 threshold (default: 50000) |
| `FRAUD_VELOCITY_5MIN_LIMIT` | fraud | Rule 2 limit (default: 3) |
| `FRAUD_DAILY_AMOUNT_LIMIT` | fraud | Rule 4 limit (default: 200000) |
| `GEMINI_CHAT_MODEL` | fraud | Gemini model (default: gemini-2.5-flash) |

---

## Stopping the Stack

```bash
# Stop all containers
docker-compose down

# Stop and remove volumes (wipes database)
docker-compose down -v
```

---

## License

MIT License — free to use, modify, and distribute.
