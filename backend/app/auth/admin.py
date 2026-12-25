"""Admin password check and the FastAPI dependency that protects admin routes."""
import hmac

from fastapi import Header, HTTPException, Query

from .. import config
from .tokens import sign, verify


def check_password(password: str) -> bool:
    return hmac.compare_digest(password.encode(), config.ADMIN_PASSWORD.encode())


def issue_admin_token() -> str:
    return sign({"r": "a"}, config.ADMIN_TOKEN_TTL)


def require_admin(authorization: str = Header(default=""), token: str = Query(default="")):
    """Accepts `Authorization: Bearer <token>` or `?token=` (needed for CSV download links)."""
    raw = authorization.removeprefix("Bearer ").strip() or token
    claims = verify(raw)
    if not claims or claims.get("r") != "a":
        raise HTTPException(status_code=401, detail="Admin login required")
