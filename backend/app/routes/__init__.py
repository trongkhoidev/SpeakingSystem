"""API routes initialization."""

from fastapi import APIRouter
from .speech_routes import router as speech_router
from .auth_routes import router as auth_router
from .user_routes import router as user_router
from .test_routes import router as test_router
from .admin_routes import router as admin_router
from .billing_routes import router as billing_router
from .practice_routes import router as practice_router

main_router = APIRouter(prefix="/api/v1")
main_router.include_router(speech_router)
main_router.include_router(auth_router)
main_router.include_router(user_router)
main_router.include_router(test_router)
main_router.include_router(admin_router)
main_router.include_router(billing_router)
main_router.include_router(practice_router)

__all__ = ["main_router"]
