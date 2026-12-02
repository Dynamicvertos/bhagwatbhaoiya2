from pydantic_settings import BaseSettings
from typing import List


class Settings(BaseSettings):
    PROJECT_NAME: str = "ILRDVS - Intelligent Land Record Digitisation and Validation System"
    DATABASE_URL: str = "sqlite:///./ilrdvs.db"
    SECRET_KEY: str = "ilrdvs-dev-secret-key-change-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480
    UPLOAD_DIR: str = "./uploads"
    MAX_UPLOAD_SIZE_MB: int = 10
    ALLOWED_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"
    DUPLICATE_REVIEW_THRESHOLD: float = 0.65

    @property
    def cors_origins(self) -> List[str]:
        return [o.strip() for o in self.ALLOWED_ORIGINS.split(",") if o.strip()]

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()
