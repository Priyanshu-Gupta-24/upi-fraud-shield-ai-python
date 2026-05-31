from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Database
    DATABASE_URL: str = "postgresql+asyncpg://user:pass@localhost:5432/upifraudshieldai_db"
    DATABASE_URL_SYNC: str = "postgresql://user:pass@localhost:5432/upifraudshieldai_db"

    # Gemini AI
    GEMINI_API_KEY: str = "your-gemini-api-key-here"
    GEMINI_CHAT_MODEL: str = "gemini-2.5-flash"
    GEMINI_EMBEDDING_MODEL: str = "models/gemini-embedding-001"
    GEMINI_TEMPERATURE: float = 0.6

    # pgvector
    PGVECTOR_DIMENSIONS: int = 768

    # Kafka
    KAFKA_BOOTSTRAP_SERVERS: str = "localhost:9092"
    KAFKA_TOPIC_FRAUD_ALERTS: str = "fraud-alerts"

    # Fraud rules
    FRAUD_HIGH_AMOUNT_THRESHOLD: float = 50000.0
    FRAUD_VELOCITY_5MIN_LIMIT: int = 3
    FRAUD_VELOCITY_1HR_LIMIT: int = 10
    FRAUD_DAILY_AMOUNT_LIMIT: float = 200000.0
    FRAUD_ODD_HOURS_START: int = 1
    FRAUD_ODD_HOURS_END: int = 4
    FRAUD_NEW_VPA_DAILY_LIMIT: int = 3
    FRAUD_ROUND_AMOUNT_THRESHOLD: float = 10000.0
    FRAUD_FAILED_ATTEMPTS_LIMIT: int = 3
    FRAUD_RAG_TOP_K: int = 3

    # App
    APP_PORT: int = 8083
    APP_ENV: str = "development"

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()
