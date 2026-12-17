"""Configuration for the API Gateway."""

from functools import lru_cache
from typing import Annotated, List

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode


DEFAULT_JWT_SECRET = "change-this-secret-in-production"


class Settings(BaseSettings):
    """Application settings."""
    
    # App
    app_name: str = "Restaurant Agent API"
    version: str = "1.0.0"
    debug: bool = False
    
    # Server
    host: str = "0.0.0.0"
    port: int = 8000
    
    # JWT
    jwt_secret: str = DEFAULT_JWT_SECRET
    jwt_algorithm: str = "HS256"
    jwt_expiration_minutes: int = 60

    # Accounts and saved chats are kept in this SQLite file
    database_path: str = "data/gateway.db"

    # Chat messages each account may send per day (each one spends AI credit)
    daily_message_limit: int = 50

    # Saved conversations kept per account
    max_conversations: int = 50
    
    # Rate Limiting
    rate_limit_per_minute: int = 60
    rate_limit_per_hour: int = 1000
    
    # CORS
    # Comma-separated in the environment, e.g.
    # CORS_ORIGINS=http://localhost:3000,http://localhost:5173
    cors_origins: Annotated[List[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://localhost:5173"]
    )
    
    # Agent Service
    agent_url: str = "http://localhost:8001"
    # How long to wait for the agent's answer. A local model on a laptop can
    # take several minutes; hosted models usually answer within seconds.
    agent_timeout_seconds: int = 300
    
    # Logging
    log_level: str = "INFO"
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"

    @field_validator("cors_origins", mode="before")
    @classmethod
    def split_cors_origins(cls, value):
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value


@lru_cache()
def get_settings() -> Settings:
    """Get application settings (cached)."""
    return Settings()


settings = get_settings()
