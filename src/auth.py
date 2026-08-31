import hmac
import os

from fastapi import Depends, Header, HTTPException, Request
from fastapi.security import (
    HTTPAuthorizationCredentials,
    HTTPBearer,
)

security = HTTPBearer(auto_error=False)

_API_KEY = os.getenv("API_KEY")

if not _API_KEY:
    raise RuntimeError(
        "API_KEY environment variable is not set. "
        "Set it before starting the server."
    )


async def get_api_key(
    request: Request,
    x_api_key: str = Header(None, alias="X-API-Key"),
    credentials: HTTPAuthorizationCredentials = Depends(security),
):
    """Support X-API-Key and Bearer authentication."""

    if x_api_key:
        if hmac.compare_digest(x_api_key, _API_KEY):
            return x_api_key

        raise HTTPException(
            status_code=401,
            detail="Invalid API key",
        )

    if credentials:
        if hmac.compare_digest(
            credentials.credentials,
            _API_KEY,
        ):
            return credentials.credentials

        raise HTTPException(
            status_code=401,
            detail="Invalid API key",
        )

    raise HTTPException(
        status_code=401,
        detail=(
            "Missing API key - provide X-API-Key header "
            "or Authorization: Bearer token"
        ),
    )