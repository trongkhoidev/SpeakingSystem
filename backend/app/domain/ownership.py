"""Ownership checks shared by test, practice and audio flows."""
import logging

from fastapi import HTTPException

from app.domain.guards import is_guest, principal_id

from app.infra.observability import client_ip
logger = logging.getLogger(__name__)


def require_owner(resource, current_user, *, detail="Resource not found"):
    if resource is None:
        raise HTTPException(404, detail)
    owner = getattr(resource, "guest_id", None) if is_guest(current_user) else getattr(resource, "user_id", None)
    if owner != principal_id(current_user):
        logger.warning("resource_access_denied", extra={"client_ip": client_ip.get(), "resource_type": type(resource).__name__})
        raise HTTPException(404, detail)
    return resource
