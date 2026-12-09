"""API routes initialization."""

from fastapi import APIRouter
from app.api.speech_routes import router as speech_router
from app.api.auth_routes import router as auth_router
from app.api.user_routes import router as user_router
from app.api.topic_routes import router as topic_router
from app.api.question_routes import router as question_router
from app.api.test_routes import router as test_router
from app.api.audio_routes import router as audio_router
from app.api.admin_routes import router as admin_router
from app.api.billing_routes import router as billing_router
from app.api.practice_routes import router as practice_router

main_router = APIRouter(prefix="/api/v1")
main_router.include_router(speech_router)
main_router.include_router(auth_router)
main_router.include_router(user_router)
main_router.include_router(topic_router)
main_router.include_router(question_router)
main_router.include_router(test_router)
main_router.include_router(audio_router)
main_router.include_router(admin_router)
main_router.include_router(billing_router)
main_router.include_router(practice_router)

__all__ = ["main_router"]
