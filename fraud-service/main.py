import logging
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.database import init_db
from app.kafka import start_producer, stop_producer
from app.routers import fraud_router

logging.basicConfig(
    level=logging.DEBUG if settings.APP_ENV == "development" else logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logging.getLogger("aiokafka").setLevel(logging.WARNING)
logging.getLogger("httpx").setLevel(logging.WARNING)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting fraud-service on port %s", settings.APP_PORT)

    # 1. Create DB tables + pgvector setup
    await init_db()

    # 2. Start Kafka producer
    await start_producer()

    # 3. Ingest RBI/NPCI knowledge base into pgvector (idempotent)
    # Runs in a thread so it doesn't block startup
    import asyncio
    from app.services.knowledge_base_service import ingest_knowledge_base
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, ingest_knowledge_base)

    yield

    await stop_producer()
    logger.info("fraud-service shut down")


app = FastAPI(
    title="UPI Fraud Shield AI — Fraud Service",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:4200"],
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
    allow_credentials=True,
    max_age=3600,
)

app.include_router(fraud_router)


# ─── Exception Handlers — mirrors GlobalExceptionHandler.java ─────────────────

@app.exception_handler(ValueError)
async def handle_value_error(request: Request, exc: ValueError):
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND,
        content={
            "status": 404,
            "error": "Not Found",
            "message": str(exc),
            "path": request.url.path,
            "timestamp": datetime.now().isoformat(),
        },
    )


@app.exception_handler(RequestValidationError)
async def handle_validation(request: Request, exc: RequestValidationError):
    field_errors = {}
    for error in exc.errors():
        loc = error.get("loc", [])
        field = str(loc[-1]) if loc else "unknown"
        field_errors[field] = error.get("msg", "Validation error")
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content={
            "status": 400,
            "error": "Bad Request",
            "message": "Validation failed",
            "path": request.url.path,
            "timestamp": datetime.now().isoformat(),
            "field_errors": field_errors,
        },
    )


@app.exception_handler(RuntimeError)
async def handle_runtime(request: Request, exc: RuntimeError):
    logger.error("RuntimeError: %s", exc, exc_info=True)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "status": 500,
            "error": "Internal Server Error",
            "message": str(exc),
            "path": request.url.path,
            "timestamp": datetime.now().isoformat(),
        },
    )


@app.exception_handler(Exception)
async def handle_generic(request: Request, exc: Exception):
    logger.error("Unexpected error: %s", exc, exc_info=True)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "status": 500,
            "error": "Internal Server Error",
            "message": "An unexpected error occurred",
            "path": request.url.path,
            "timestamp": datetime.now().isoformat(),
        },
    )
