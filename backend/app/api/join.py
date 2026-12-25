"""POST /api/join: student joins a room and receives a signed token."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .. import config, db
from ..auth.tokens import sign
from ..rooms.manager import manager
from ..rooms.state import now_ms

router = APIRouter()


class JoinIn(BaseModel):
    code: str = Field(min_length=6, max_length=6)
    name: str = Field(min_length=1, max_length=40)
    roll_no: str = Field(min_length=1, max_length=30)


@router.post("/api/join")
async def join(body: JoinIn):
    name, roll_no = body.name.strip(), body.roll_no.strip().upper()
    if not name or not roll_no:
        raise HTTPException(422, "Name and roll number are required")
    room, player = await manager.join(db.pool, body.code, name, roll_no)
    if room is None:
        raise HTTPException(404, "Room not found, or the quiz has finished")
    token = sign({"r": "s", "pid": player.id, "rid": room.id}, config.STUDENT_TOKEN_TTL)
    return {"token": token, "name": player.name, "code": room.code, "now": now_ms()}
