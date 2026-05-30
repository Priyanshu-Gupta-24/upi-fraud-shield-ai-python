from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import settings

# Async engine — used by FastAPI endpoints
engine = create_async_engine(
    settings.DATABASE_URL,
    pool_size=10,
    max_overflow=0,
    pool_pre_ping=True,
    echo=False,
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
    autocommit=False,
)

# Sync engine — used by the fraud rules engine for raw SQL queries
# (mirrors JdbcTemplate usage in FraudRulesEngine.java)
sync_engine = create_engine(
    settings.DATABASE_URL_SYNC,
    pool_size=10,
    max_overflow=0,
    pool_pre_ping=True,
    echo=False,
)

SyncSessionLocal = sessionmaker(bind=sync_engine, autocommit=False, autoflush=False)


class Base(DeclarativeBase):
    pass


async def get_db() -> AsyncSession:
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def init_db():
    """Create all tables on startup."""
    async with engine.begin() as conn:
        from app.models import fraud_alert  # noqa: F401
        await conn.run_sync(Base.metadata.create_all)
    _init_vector_store_table()


def _init_vector_store_table():
    """Ensure pgvector extension and vector_store table exist."""
    from sqlalchemy import text
    with sync_engine.connect() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS vector_store (
                id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                content TEXT NOT NULL,
                metadata JSONB,
                embedding vector(768)
            )
        """))
        conn.execute(text("""
            CREATE INDEX IF NOT EXISTS vector_store_embedding_idx
            ON vector_store USING hnsw (embedding vector_cosine_ops)
        """))
        conn.commit()
