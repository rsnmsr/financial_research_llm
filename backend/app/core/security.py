import hmac
from ipaddress import ip_address

from fastapi import Header, HTTPException, Request, status

from app.core.config import settings


def require_api_access(
    request: Request,
    x_api_key: str | None = Header(default=None),
) -> None:
    expected = (
        settings.app_api_key.get_secret_value()
        if settings.app_api_key is not None
        else None
    )
    supplied = x_api_key or ""

    if expected:
        if not supplied or not hmac.compare_digest(supplied, expected):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="A valid X-API-Key header is required",
                headers={"WWW-Authenticate": "ApiKey"},
            )
        return

    client_host = request.client.host if request.client else ""
    try:
        is_loopback = ip_address(client_host).is_loopback
    except ValueError:
        is_loopback = client_host == "localhost"

    if not is_loopback:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Non-local API access requires APP_API_KEY to be configured",
        )
