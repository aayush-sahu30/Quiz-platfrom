"""The single WebSocket route: /ws?token=...  (admins also pass &room=CODE)."""
import asyncio
import json
import logging
import time
import uuid
from collections import deque

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from .. import config, db
from ..auth.tokens import verify
from ..rooms.manager import manager
from ..scoring.submit import submit_answer
from . import messages as m
from .connections import connections
from .resume import welcome

router = APIRouter()
log = logging.getLogger("quiz.ws")


class Limiter:
    """Per-connection rate limit: at most `limit` messages per `window` seconds."""

    def __init__(self, limit=40, window=10.0):
        self.limit, self.window, self.stamps = limit, window, deque()

    def allow(self) -> bool:
        now = time.monotonic()
        while self.stamps and now - self.stamps[0] > self.window:
            self.stamps.popleft()
        if len(self.stamps) >= self.limit:
            return False
        self.stamps.append(now)
        return True


def parse(raw: str):
    try:
        msg = json.loads(raw)
        return msg if isinstance(msg, dict) else None
    except ValueError:
        return None


@router.websocket("/ws")
async def ws_endpoint(ws: WebSocket, token: str = "", room: str = ""):
    await ws.accept()
    claims = verify(token)
    try:
        if not claims:
            await ws.close(code=4401)
        elif claims.get("r") == "s":
            await student_session(ws, claims)
        elif claims.get("r") == "a":
            await admin_session(ws, room)
        else:
            await ws.close(code=4401)
    except WebSocketDisconnect:
        pass
    except Exception:
        log.exception("websocket error")


async def student_session(ws: WebSocket, claims: dict):
    room = manager.by_id.get(claims.get("rid"))
    player = room.players.get(claims.get("pid")) if room else None
    if not room or not player:
        await ws.close(code=4404)
        return
    # The token's "sf" claim must match this participant's CURRENT secret fingerprint. An
    # admin resetting a student's session (see api/admin.reset_participant_secret) changes
    # player.secret_fp immediately, which makes an old device's already-issued token fail
    # this check right away — it is actually logged out, not merely unable to rejoin later
    # while still quietly able to reconnect with the old token for hours.
    if claims.get("sf") != player.secret_fp:
        await ws.close(code=4401)
        return
    limiter = Limiter()
    await connections.add_student(room.id, player.id, ws)
    try:
        await ws.send_text(m.dumps(welcome(room, player.id)))
        while True:
            raw = await asyncio.wait_for(ws.receive_text(), timeout=config.IDLE_TIMEOUT_SEC)
            if not limiter.allow():
                await ws.close(code=4429)
                return
            msg = parse(raw)
            if not msg:
                continue
            if msg.get("t") == m.PING:
                await ws.send_text(m.dumps({"t": m.PONG}))
            elif msg.get("t") == m.ANSWER:
                await handle_answer(ws, room, player, msg)
    except asyncio.TimeoutError:
        try:
            await ws.close(code=1001)
        except Exception:
            pass
    finally:
        connections.remove_student(room.id, player.id, ws)


async def handle_answer(ws, room, player, msg):
    try:
        sid = uuid.UUID(str(msg["sid"]))
        qpos, option = int(msg["q"]), int(msg["o"])
    except (KeyError, ValueError, TypeError):
        return
    code = await submit_answer(db.pool, room, player, sid, qpos, option)
    await ws.send_text(m.dumps({"t": m.ACK, "sid": str(sid), "r": code}))


async def admin_session(ws: WebSocket, code: str):
    room = manager.get_by_code(code)
    if not room:
        await ws.close(code=4404)
        return
    connections.add_admin(room.id, ws)
    try:
        await ws.send_text(m.dumps(manager.admin_state(room)))
        while True:
            msg = parse(await ws.receive_text())
            if not msg:
                continue
            if msg.get("t") == m.ADMIN:
                await manager.handle_admin(room, str(msg.get("a")))
            elif msg.get("t") == m.PING:
                await ws.send_text(m.dumps({"t": m.PONG}))
    finally:
        connections.remove_admin(room.id, ws)
