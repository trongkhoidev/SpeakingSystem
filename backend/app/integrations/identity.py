"""Google OIDC verification with a cached, process-wide HTTP transport."""
import asyncio
from functools import lru_cache

import requests
from google.auth.transport.requests import Request
from google.oauth2 import id_token

from app.resilience import external_call


class VerificationRequest(Request):
    def __call__(self, url, method="GET", body=None, headers=None, timeout=5, **kwargs):
        return super().__call__(url, method, body, headers, timeout=5, **kwargs)


@lru_cache
def google_transport():
    return VerificationRequest(session=requests.Session())


async def verify_google_token(value, client_id):
    return await external_call.run(
        "google-identity",
        lambda: asyncio.to_thread(id_token.verify_oauth2_token, value, google_transport(), client_id),
        timeout=6,
        retries=0,
    )
