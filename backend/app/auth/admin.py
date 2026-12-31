"""Admin password check and the FastAPI dependency that protects admin routes."""
import hmac

from fastapi import Header, HTTPException

from .. import config
from .tokens import sign, verify


def check_password(password: str) -> bool:
    return hmac.compare_digest(password.encode(), config.ADMIN_PASSWORD.encode())


def issue_admin_token() -> str:
    return sign({"r": "a"}, config.ADMIN_TOKEN_TTL)


def require_admin(authorization: str = Header(default="")):
    """Requires `Authorization: Bearer <token>` only.

    An earlier version also accepted the token as a `?token=` query parameter, so that the
    CSV download could be a plain clickable link. A URL containing a live admin login can end
    up in browser history, a shared machine's autocomplete, or a proxy's access log, and this
    one stays valid for hours even after the admin logs out. The frontend now fetches the CSV
    with the header instead (see Admin.jsx), so the query-parameter path is removed entirely
    rather than merely discouraged.
    """
    raw = authorization.removeprefix("Bearer ").strip()
    claims = verify(raw)
    if not claims or claims.get("r") != "a":
        raise HTTPException(status_code=401, detail="Admin login required")
