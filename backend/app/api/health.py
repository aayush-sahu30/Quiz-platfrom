"""GET /health: used by Container Apps probes and for a quick manual check."""
from fastapi import APIRouter

from ..rooms.manager import manager

router = APIRouter()


@router.get("/health")
async def health():
    return {"ok": True, "rooms": len(manager.by_id)}
