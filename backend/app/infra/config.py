"""Configuration management using environment variables."""

import os
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Optional


_BACKEND_DIR = Path(__file__).resolve().parents[2]
# Repo-root .env first, backend/.env overrides it; real env vars override both.
_ENV_FILES = (_BACKEND_DIR.parent / ".env", _BACKEND_DIR / ".env")


class Settings(BaseSettings):
    """Application settings."""
    
    model_config = SettingsConfigDict(
        env_file=_ENV_FILES,
        extra="allow"  # Allow extra env vars without validation errors
    )
    
    # FastAPI
    APP_NAME: str = "LexiLearn API"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = os.getenv("DEBUG", "False").lower() == "true"
    
    # Server
    HOST: str = os.getenv("HOST", "0.0.0.0")
    PORT: int = int(os.getenv("PORT", 8000))
    FRONTEND_URL: str = os.getenv("FRONTEND_URL", "http://localhost:5173")
    
    # LLM (Gemini, GPT, or DeepSeek)
    LLM_PROVIDERS: str = "groq,openai"
    LLM_MODEL_GEMINI: str = "gemini-2.5-flash"
    LLM_MODEL_OPENAI: str = "gpt-4o-mini"
    LLM_MODEL_DEEPSEEK: str = "deepseek-chat"
    LLM_MODEL_GROQ: str = "openai/gpt-oss-120b"
    LLM_TIMEOUT_SECONDS: float = 30
    PROVIDER_CONCURRENCY: int = 25
    PROVIDER_QUEUE_TIMEOUT_SECONDS: float = 5
    EMBEDDING_PROVIDERS: str = "gemini,openai"
    EMBEDDING_MODEL_GEMINI: str = "gemini-embedding-001"
    EMBEDDING_MODEL_OPENAI: str = "text-embedding-3-small"
    EMBEDDING_TIMEOUT_SECONDS: float = 8
    GEMINI_API_KEY: Optional[str] = os.getenv("GEMINI_API_KEY")
    OPENAI_API_KEY: Optional[str] = os.getenv("OPENAI_API_KEY")
    OPENAI_TRANSCRIPTION_MODEL: str = os.getenv("OPENAI_TRANSCRIPTION_MODEL", "gpt-transcribe")
    OPENAI_TRANSCRIPTION_TIMEOUT_SECONDS: float = float(
        os.getenv("OPENAI_TRANSCRIPTION_TIMEOUT_SECONDS", "90")
    )
    DEEPSEEK_API_KEY: Optional[str] = os.getenv("DEEPSEEK_API_KEY")
    GROQ_API_KEY: Optional[str] = os.getenv("GROQ_API_KEY")
    
    TRANSCRIPTION_PROVIDER: str = "openai"
    PHONEME_MODEL_DIR: str = "models/phoneme"
    PRONUNCIATION_EVALUATOR: str = "auto"
    ASSESSMENT_CONCURRENCY: int = 25
    ASSESSMENT_QUEUE_TIMEOUT_SECONDS: float = 5
    ASSESSMENT_TIMEOUT_SECONDS: float = 120
    FFPROBE_TIMEOUT_SECONDS: float = 2
    FFMPEG_TIMEOUT_SECONDS: float = 5
    BLOB_TIMEOUT_SECONDS: float = 4
    # Cosine bands for gemini-embedding-001 (calibrated 2026-12-07): below the first is off-topic,
    # at or above the second is on-topic, and the band between is decided by an LLM.
    RELEVANCE_SIMILARITY_THRESHOLD: float = 0.50
    RELEVANCE_ACCEPT_THRESHOLD: float = 0.65
    CHARGE_OFF_TOPIC: bool = False
    STT_PRICE_USD_PER_MINUTE: float = 0.0045
    LLM_PRICES_USD_PER_MTOKENS: dict[str, tuple[float, float]] = {}
    DAILY_COST_ALERT_USD: float = 27
    DB_RECOVERY_SECONDS: float = 25
    LOCAL_WHISPER_MODEL: str = "large-v2"
    # Apple GPU (MPS) is about 2x faster than CPU on Apple Silicon. Falls back to CPU int8 when unavailable.
    LOCAL_WHISPER_DEVICE: str = "mps"
    LOCAL_WHISPER_COMPUTE_TYPE: str = "float16"

    # Azure SQL
    DB_SERVER: str = os.getenv("DB_SERVER", "")
    DB_NAME: str = os.getenv("DB_NAME", "")
    DB_USER: str = os.getenv("DB_USER", "")
    DB_PASSWORD: str = os.getenv("DB_PASSWORD", "")
    DB_DRIVER: str = os.getenv("DB_DRIVER", "ODBC Driver 18 for SQL Server")
    
    @property
    def DATABASE_URL(self) -> str:
        import urllib.parse
        encoded_password = urllib.parse.quote_plus(self.DB_PASSWORD)
        params = f"driver={self.DB_DRIVER.replace(' ', '+')}&connect+timeout=30"
        if "18" in self.DB_DRIVER:
            params += "&TrustServerCertificate=yes"
        return f"mssql+pyodbc://{self.DB_USER}:{encoded_password}@{self.DB_SERVER}/{self.DB_NAME}?{params}"

    # Google OAuth
    GOOGLE_CLIENT_ID: str = os.getenv("GOOGLE_CLIENT_ID", "")
    GOOGLE_CLIENT_SECRET: str = os.getenv("GOOGLE_CLIENT_SECRET", "")
    GOOGLE_CONF_URL: str = "https://accounts.google.com/.well-known/openid-configuration"

    # JWT Security
    JWT_SECRET: str = os.getenv("JWT_SECRET", "")
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  # 24 hours per design

    # Admin bootstrap
    ADMIN_EMAILS: str = os.getenv("ADMIN_EMAILS", "")
    
    # Storage
    AZURE_STORAGE_CONNECTION_STRING: str = os.getenv("AZURE_STORAGE_CONNECTION_STRING", "")
    AUDIO_STORAGE_BUCKET: str = os.getenv("AUDIO_STORAGE_BUCKET", "audio-recordings")
    
    # Business rules
    MAX_AUDIO_UPLOAD_BYTES: int = 25 * 1024 * 1024  # same ceiling as the transcription API
    EXPLAIN_MORE_COST: int = 2  # tokens charged per "explain more" call
    SOCIAL_REWARD_ENABLED: bool = False  # follow rewards cannot be verified server-side yet
    MAX_NEW_GUEST_TRIALS_PER_IP_PER_DAY: int = 10

    # CORS
    @property
    def CORS_ORIGINS(self) -> list[str]:
        origins = [
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:8080",
            "http://127.0.0.1:8080",
            "https://speakingsystem-production-ec7b.up.railway.app",
            "https://speakingsystem.up.railway.app",
        ]
        
        env_frontend = os.getenv("FRONTEND_URL")
        if env_frontend:
            origins.append(env_frontend)
            # Add version without trailing slash if present
            if env_frontend.endswith("/"):
                origins.append(env_frontend[:-1])
            else:
                origins.append(f"{env_frontend}/")
        
        return list(set(origins))  # Remove duplicates


settings = Settings()
