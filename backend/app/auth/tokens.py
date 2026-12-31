"""Small HMAC-signed tokens (no extra dependency)."""
import base64
import hashlib
import hmac
import json
import time

from .. import config


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _signature(body: str) -> str:
    digest = hmac.new(config.TOKEN_SECRET.encode(), body.encode(), hashlib.sha256).digest()
    return _b64(digest)


def sign(payload: dict, ttl: int) -> str:
    data = {**payload, "exp": int(time.time()) + ttl}
    body = _b64(json.dumps(data, separators=(",", ":")).encode())
    return f"{body}.{_signature(body)}"


def verify(token: str) -> dict | None:
    try:
        body, sig = token.split(".")
        if not hmac.compare_digest(sig, _signature(body)):
            return None
        data = json.loads(_unb64(body))
        if data.get("exp", 0) < time.time():
            return None
        return data
    except Exception:
        return None
