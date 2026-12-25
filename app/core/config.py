from urllib.parse import quote_plus
from typing import Any
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import field_validator, Field
import json

class Settings(BaseSettings):
    APP_NAME: str = ""
    DEBUG: bool = False
    ENVIRONMENT: str = ""

    POSTGRES_USER: str = ""
    POSTGRES_PASSWORD: str = ""
    POSTGRES_SERVER: str = ""
    POSTGRES_DB: str = ""
    POSTGRES_PORT: int = 5432

    JWT_SECRET_KEY: str = ""
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 90

    MICROSOFT_TENANT_ID: str = ""
    MICROSOFT_CLIENT_ID: str = ""
    MICROSOFT_CLIENT_SECRET: str = ""
    MICROSOFT_REDIRECT_URI: str = ""

    # Branding (override via environment variables for your own deployment)
    COMPANY_NAME: str = "Northwind Technologies"
    APP_DISPLAY_NAME: str = "Northwind Project Management"
    # Prefix used when auto-generating project codes, e.g. NWT-ENG-001
    PROJECT_CODE_PREFIX: str = "NWT"

    # Email settings (mailbox used to send notifications through Microsoft Graph)
    SENDER_EMAIL: str = "noreply@example.com"

    FRONTEND_URL: str = "http://localhost:3000"

    CORS_ORIGINS: Any = Field(default=['http://localhost:3000'])

    @field_validator('CORS_ORIGINS', mode='before')
    @classmethod
    def parse_cors_origins(cls, v):
        if isinstance(v, list):
            return v
        if isinstance(v, str):
            # Try to parse as JSON first
            try:
                parsed = json.loads(v)
                if isinstance(parsed, list):
                    return parsed
            except json.JSONDecodeError:
                pass
            # Handle comma-separated string
            return [origin.strip() for origin in v.split(',') if origin.strip()]
        return ['http://localhost:3000']

    # Logging settings
    LOG_LEVEL: str = "INFO"
    LOG_DIR: str = "logs"
    LOG_TO_FILE: bool = True

    model_config = SettingsConfigDict(env_file=".env", case_sensitive=True)

    @property
    def database_url(self) -> str:
        password = quote_plus(self.POSTGRES_PASSWORD)
        # Check if using Cloud SQL Unix socket
        if self.POSTGRES_SERVER.startswith('/cloudsql/'):
            # Unix socket connection for Cloud SQL
            return f"postgresql+asyncpg://{self.POSTGRES_USER}:{password}@/{self.POSTGRES_DB}?host={self.POSTGRES_SERVER}"
        else:
            # TCP connection
            return f"postgresql+asyncpg://{self.POSTGRES_USER}:{password}@{self.POSTGRES_SERVER}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"

    @property
    def database_url_sync(self) -> str:
        password = quote_plus(self.POSTGRES_PASSWORD)
        # Check if using Cloud SQL Unix socket
        if self.POSTGRES_SERVER.startswith('/cloudsql/'):
            # Unix socket connection for Cloud SQL
            return f"postgresql+psycopg2://{self.POSTGRES_USER}:{password}@/{self.POSTGRES_DB}?host={self.POSTGRES_SERVER}"
        else:
            # TCP connection
            return f"postgresql+psycopg2://{self.POSTGRES_USER}:{password}@{self.POSTGRES_SERVER}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"

    @property
    def microsoft_authority(self) -> str:
        return f"https://login.microsoftonline.com/{self.MICROSOFT_TENANT_ID}"

    @property
    def microsoft_auth_url(self) -> str:
        return f"{self.microsoft_authority}/oauth2/v2.0/authorize"

    @property
    def microsoft_token_url(self) -> str:
        return f"{self.microsoft_authority}/oauth2/v2.0/token"

settings = Settings()
