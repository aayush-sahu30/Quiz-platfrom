"""POST /api/join: student joins a room and receives a signed token.

A roll number is not a secret, so joining with only a room code, name and roll number would
let anyone who knows a classmate's roll number take over their session. To stop that, the
FIRST join for a given (room, roll number) is issued a random `join_secret`, which the
frontend stores locally and must send back on any LATER call to /api/join for that same
roll number (an already-open WebSocket session never needs to call this again; only a new
browser/device without the stored secret does). If the secret is missing or wrong, we return
409 rather than letting the request through, and tell the student to ask the admin for help.
The admin can clear a participant's secret (see api/admin.py) to let them rejoin fresh after
losing their device.
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .. import config, db
from ..auth.tokens import sign
from ..rooms.manager import manager, secret_fingerprint
from ..rooms.state import now_ms

router = APIRouter()


class JoinIn(BaseModel):
    code: str = Field(min_length=6, max_length=6)
    name: str = Field(min_length=1, max_length=40)
    roll_no: str = Field(min_length=1, max_length=30)
    rejoin_secret: str | None = Field(default=None, max_length=64)


@router.post("/api/join")
async def join(body: JoinIn):
    name, roll_no = body.name.strip(), body.roll_no.strip().upper()
    if not name or not roll_no:
        raise HTTPException(422, "Name and roll number are required")
    room, player, secret_or_flag = await manager.join(db.pool, body.code, name, roll_no, body.rejoin_secret)
    if secret_or_flag == "claimed":
        raise HTTPException(
            409,
            "This roll number has already joined from another device. "
            "If that was you, use the same device, or ask the admin to reset your session.",
        )
    if secret_or_flag == "full":
        raise HTTPException(409, "This room is full.")
    if room is None:
        raise HTTPException(404, "Room not found, or the quiz has finished")
    # "sf" (secret fingerprint) is checked on every WebSocket connect (see ws/endpoint.py). If
    # an admin later resets this participant's session, their fingerprint changes immediately,
    # which makes THIS token stop working right away — not just unable to rejoin later while
    # still silently usable to reconnect for up to STUDENT_TOKEN_TTL.
    token = sign(
        {"r": "s", "pid": player.id, "rid": room.id, "sf": secret_fingerprint(secret_or_flag)},
        config.STUDENT_TOKEN_TTL,
    )
    return {
        "token": token, "name": player.name, "code": room.code, "now": now_ms(),
        "rejoin_secret": secret_or_flag,   # store this; send it back if /api/join is ever called again
    }
