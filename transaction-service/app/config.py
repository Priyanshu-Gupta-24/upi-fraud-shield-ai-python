from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Database
    DATABASE_URL: str = "postgresql+asyncpg://user:pass@localhost:5432/upifraudshieldai_db"

    # JWT
    JWT_SECRET: str = "your-actual-512-bit-hmac-sha256-secret-here"
    JWT_ALGORITHM: str = "HS256"

    # Kafka
    KAFKA_BOOTSTRAP_SERVERS: str = "localhost:9092"
    KAFKA_TOPIC_TRANSACTION_CREATED: str = "transaction-created"

    # Fraud Service
    FRAUD_SERVICE_URL: str = "http://localhost:8083"
    FRAUD_SERVICE_CONNECT_TIMEOUT: float = 5.0
    FRAUD_SERVICE_READ_TIMEOUT: float = 300.0

    # App
    APP_PORT: int = 8082
    APP_ENV: str = "development"

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()
