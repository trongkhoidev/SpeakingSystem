"""Structured, correlated and redacted process logging."""
from contextvars import ContextVar
import logging
import re
import traceback
import uuid

from pythonjsonlogger import jsonlogger

from app.infra.config import settings

request_id: ContextVar[str | None] = ContextVar("request_id", default=None)
client_ip: ContextVar[str | None] = ContextVar("client_ip", default=None)
SAFE_ID = re.compile(r"[A-Za-z0-9._:-]{1,100}")
SECRET_PATTERNS = re.compile(
    r"(?i)\bBearer\s+[^\s,;'\"\]}]+"
    r"|\b(?:sk-[A-Za-z0-9_-]+|gsk_[A-Za-z0-9_-]+|AIza[A-Za-z0-9_-]+)"
    r"|\b(?:mssql\+pyodbc|mssql|sqlserver)://[^\s'\"\]]+"
    r"|DefaultEndpointsProtocol=[^\r\n'\"\]]+"
    r"|\b(?:Password|PWD|AccountKey|SharedAccessSignature|SharedAccessKey|sig)=([^\s;&,'\"\]]+)"
)


class RedactSecrets(logging.Filter):
    def clean(self, value: str) -> str:
        value = SECRET_PATTERNS.sub("[REDACTED]", value)
        for secret in (
            settings.DB_PASSWORD, settings.DATABASE_URL, settings.AZURE_STORAGE_CONNECTION_STRING,
            settings.OPENAI_API_KEY, settings.GEMINI_API_KEY, settings.GROQ_API_KEY,
            settings.DEEPSEEK_API_KEY, settings.GOOGLE_CLIENT_SECRET, settings.JWT_SECRET,
        ):
            if secret:
                value = value.replace(secret, "[REDACTED]")
        return value

    def clean_extra(self, value):
        if isinstance(value, str):
            return self.clean(value)
        if isinstance(value, dict):
            return {key: self.clean_extra(item) for key, item in value.items()}
        if isinstance(value, (list, tuple)):
            return type(value)(self.clean_extra(item) for item in value)
        return value

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg, record.args = self.clean(record.getMessage()), ()
        record.request_id = request_id.get()
        if record.exc_info:
            record.exc_text = self.clean("".join(traceback.format_exception(*record.exc_info)))
            record.exc_info = None
        for key, value in vars(record).items():
            setattr(record, key, self.clean_extra(value))
        return True


def configure_logging():
    handler = logging.StreamHandler()
    handler.addFilter(RedactSecrets())
    handler.setFormatter(jsonlogger.JsonFormatter("%(asctime)s %(levelname)s %(name)s %(request_id)s %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        logger = logging.getLogger(name)
        logger.handlers.clear()
        logger.propagate = True
    for name in ("httpx", "httpcore", "azure"):
        logging.getLogger(name).setLevel(logging.WARNING)


class RequestCorrelation:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        candidate = next((value.decode("latin-1") for name, value in scope["headers"] if name == b"x-request-id"), "")
        correlation = candidate if SAFE_ID.fullmatch(candidate) else str(uuid.uuid4())
        scope.setdefault("state", {})["request_id"] = correlation
        token = request_id.set(correlation)
        ip_token = client_ip.set(scope["client"][0] if scope.get("client") else None)

        async def send_with_id(message):
            if message["type"] == "http.response.start":
                message["headers"] = list(message.get("headers", []))
                message["headers"].append((b"x-request-id", correlation.encode("ascii")))
                logging.getLogger(__name__).info("request_completed", extra={"status": message["status"]})
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        finally:
            client_ip.reset(ip_token)
            request_id.reset(token)
