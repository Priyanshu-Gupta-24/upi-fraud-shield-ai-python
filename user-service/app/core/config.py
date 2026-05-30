from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    DATABASE_URL: str = "postgresql://user:pass@localhost:5432/upifraudshieldai_db"
    JWT_SECRET: str = "ufsai-jwt-secret-key-change-in-production-minimum-256-bits"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRATION_MS: int = 86400000  # 24 hours in milliseconds
    KAFKA_BOOTSTRAP_SERVERS: str = "localhost:9092"
    KAFKA_TOPIC_USER_EVENTS: str = "user-events"
    SERVICE_PORT: int = 8081

    class Config:
        env_file = ".env"


settings = Settings()
