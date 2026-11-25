"""Main FastAPI application."""

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager
import logging
import threading
import warnings
from app.core.config import settings
from app.routes import main_router

# Suppress minor runtime warnings that don't affect functionality
warnings.filterwarnings("ignore", category=RuntimeWarning, module="pydub.*")

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def _preload_local_whisper() -> None:
    try:
        from app.services.local_whisper_service import preload_model
        preload_model()
        logger.info("✅ Local Whisper model ready")
    except Exception as e:
        logger.error(f"❌ Local Whisper model failed to load: {e}", exc_info=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage app startup and shutdown."""

    logger.info(f"🚀 {settings.APP_NAME} v{settings.APP_VERSION} starting...")
    logger.info(f"🌐 Environment: {'Debug' if settings.DEBUG else 'Production'}")
    logger.info(f"🔒 CORS Allowed Origins: {settings.CORS_ORIGINS}")

    # Run database migrations
    try:
        from migrate_db import migrate
        migrate()
        logger.info("✅ Database migration check complete")
    except Exception as e:
        logger.error(f"❌ Database migration failed: {e}", exc_info=True)

    if settings.TRANSCRIPTION_PROVIDER.strip().lower() == "local":
        # Load in the background so startup is not blocked by the first-run weight download.
        # Requests wait on the same loader lock, so none can start on a half-loaded model.
        threading.Thread(target=_preload_local_whisper, name="whisper-preload", daemon=True).start()

    logger.info("✅ App ready — database will connect on first request")

    yield

    logger.info("Shutting down services...")


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    debug=settings.DEBUG,
    lifespan=lifespan,
)

# ============ MIDDLEWARE SETUP ============

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Total-Count"],
)


# ============ ERROR HANDLERS ============

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Log uncaught exceptions; never send internal error text to the client."""
    logger.error(f"Unhandled exception on {request.url.path}: {exc}", exc_info=True)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


# ============ ROUTES ============

app.include_router(main_router)


@app.get("/health", tags=["health"])
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
    }


@app.get("/", tags=["root"])
async def root():
    """Root endpoint with API documentation."""
    return {
        "message": f"Welcome to {settings.APP_NAME}",
        "docs": "/docs",
        "version": settings.APP_VERSION,
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.DEBUG,
    )
