"""Main FastAPI application."""
import asyncio
from contextlib import asynccontextmanager, suppress
import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import main_router
from app.domain.health import readiness
from app.domain.maintenance import maintain_pending_work
from app.infra.config import settings
from app.infra.observability import RequestCorrelation, configure_logging

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    if not settings.JWT_SECRET:
        raise RuntimeError("JWT_SECRET must be set; refusing to start with an empty signing secret")
    app.state.migration_ok = False
    maintenance = None
    try:
        from migrate_db import migrate

        await asyncio.to_thread(migrate)
        app.state.migration_ok = True
        maintenance = asyncio.create_task(maintain_pending_work())
    except Exception as error:
        logger.error("migration_failed", extra={"error_type": type(error).__name__}, exc_info=True)
    try:
        yield
    finally:
        if maintenance:
            maintenance.cancel()
            with suppress(asyncio.CancelledError):
                await maintenance


app = FastAPI(title=settings.APP_NAME, version=settings.APP_VERSION, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware, allow_origins=settings.CORS_ORIGINS, allow_credentials=True,
    allow_methods=["*"], allow_headers=["*"], expose_headers=["X-Total-Count", "X-Request-ID", "Retry-After"],
)
app.add_middleware(RequestCorrelation)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error("unhandled_request_exception", extra={"error_type": type(exc).__name__})
    headers = {"X-Request-ID": request.state.request_id} if hasattr(request.state, "request_id") else None
    return JSONResponse(status_code=500, content={"detail": "Internal server error"}, headers=headers)


app.include_router(main_router)


@app.get("/health", tags=["health"])
async def health_check():
    return {"status": "healthy", "service": settings.APP_NAME, "version": settings.APP_VERSION}


@app.get("/ready", tags=["health"])
async def ready_check(request: Request):
    result = await readiness(getattr(request.app.state, "migration_ok", False))
    if result["status"] != "ready":
        logger.warning("readiness_degraded", extra=result)
    return JSONResponse(result, status_code=200 if result["status"] == "ready" else 503)


@app.get("/", tags=["root"])
async def root():
    return {"message": f"Welcome to {settings.APP_NAME}", "docs": "/docs", "version": settings.APP_VERSION}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host=settings.HOST, port=settings.PORT, reload=settings.DEBUG)
