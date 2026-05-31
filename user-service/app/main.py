import logging
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.core.database import Base, engine
from app.kafka.producer import get_producer,stop_producer
from app.routers import auth, users

logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s  %(levelname)-8s %(name)s — %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    import asyncio
    from app.kafka.user_events import set_main_loop
    Base.metadata.create_all(bind=engine)
    await get_producer()
    set_main_loop(asyncio.get_event_loop())
    logger.info("User service started on port %s", settings.SERVICE_PORT)
    yield
    await stop_producer()
    logger.info("User service shut down cleanly")


app = FastAPI(
    title="UPI Fraud Shield AI — User Service",
    description="User registration, authentication, and UPI VPA management",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:4200"],
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
    allow_credentials=True,
    max_age=3600,
)

app.include_router(auth.router)
app.include_router(users.router)


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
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


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error("Unhandled error on %s: %s", request.url.path, exc, exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            "status": 500,
            "error": "Internal Server Error",
            "message": "An unexpected error occurred",
            "path": request.url.path,
            "timestamp": datetime.now().isoformat(),
        },
    )


@app.get("/")
def root():
    return {"service": "user-service", "port": settings.SERVICE_PORT, "status": "UP"}
