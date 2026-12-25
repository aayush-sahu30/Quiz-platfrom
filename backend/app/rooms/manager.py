"""Room manager: live in-memory state and the question lifecycle.

lobby -> open -> closed -> open -> ... -> finished
Scores and leaderboards are only produced when a question closes.
"""
import asyncio
import logging
import secrets

from .. import config, db
from ..leaderboard.builder import refresh_results
from ..ws import messages as m
from ..ws.connections import connections
from .state import CLOSED, FINISHED, LOBBY, OPEN, Player, Room, ms_to_dt, now_ms

log = logging.getLogger("quiz.rooms")
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"   # no 0/O/1/I/L to avoid typing mistakes


async def load_questions(conn, quiz_id: int) -> list:
    rows = await conn.fetch(
        """SELECT id, body, options, correct_option, points, time_limit_sec
           FROM question WHERE quiz_id = $1 ORDER BY position""",
        quiz_id,
    )
    return [dict(r) for r in rows]


async def persist_state(room: Room):
    """Checkpoint so a restarted backend knows where the quiz was."""
    await db.pool.execute(
        """UPDATE room SET status=$1, current_pos=$2, question_started_at=$3, question_deadline=$4
           WHERE id=$5""",
        room.status, room.pos, ms_to_dt(room.started_ms), ms_to_dt(room.deadline_ms), room.id,
    )


class RoomManager:
    def __init__(self):
        self.by_code: dict[str, Room] = {}
        self.by_id: dict[int, Room] = {}

    def add(self, room: Room):
        self.by_code[room.code] = room
        self.by_id[room.id] = room

    def get_by_code(self, code: str):
        return self.by_code.get((code or "").strip().upper())

    # ---------- setup ----------
    async def create_room(self, pool, quiz_id: int) -> Room:
        async with pool.acquire() as conn:
            questions = await load_questions(conn, quiz_id)
            if not questions:
                raise ValueError("Quiz has no questions")
            row, code = None, ""
            for _ in range(20):
                code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(6))
                row = await conn.fetchrow(
                    "INSERT INTO room (quiz_id, code) VALUES ($1, $2) ON CONFLICT DO NOTHING RETURNING id",
                    quiz_id, code,
                )
                if row:
                    break
            if not row:
                raise RuntimeError("Could not allocate a room code")
        room = Room(id=row["id"], code=code, quiz_id=quiz_id, questions=questions)
        self.add(room)
        return room

    async def join(self, pool, code: str, name: str, roll_no: str):
        room = self.get_by_code(code)
        if room is None or room.status == FINISHED:
            return None, None
        row = await pool.fetchrow(
            """INSERT INTO participant (room_id, roll_no, name) VALUES ($1, $2, $3)
               ON CONFLICT (room_id, roll_no) DO UPDATE SET name = EXCLUDED.name, last_seen = now()
               RETURNING id, score, total_time_ms""",
            room.id, roll_no, name,
        )
        player = room.players.get(row["id"])
        if player is None:
            player = Player(id=row["id"], name=name, roll_no=roll_no,
                            score=row["score"], time_ms=row["total_time_ms"])
            room.players[player.id] = player
        player.name = name
        return room, player

    # ---------- admin actions ----------
    async def handle_admin(self, room: Room, action: str):
        if action == "start" and room.status == LOBBY:
            await self.open_next(room)
        elif action == "next" and room.status == CLOSED:
            await self.open_next(room)
        elif action == "close" and room.status == OPEN:
            await self.close_question(room)
        elif action == "end":
            await self.finish(room)
        await connections.send_admins(room.id, m.dumps(self.admin_state(room)))

    def admin_state(self, room: Room) -> dict:
        return {"t": m.ADMIN_STATE, "code": room.code, "st": room.status, "pos": room.pos,
                "n": len(room.questions), "players": len(room.players),
                "online": connections.count(room.id), "dl": room.deadline_ms, "top": room.top}

    # ---------- lifecycle (public methods take the room lock) ----------
    async def open_next(self, room: Room):
        async with room.lock:
            await self._open_next(room)

    async def close_question(self, room: Room, expected_pos: int | None = None):
        async with room.lock:
            await self._close(room, expected_pos)

    async def finish(self, room: Room):
        async with room.lock:
            await self._close(room)
            await self._finish(room)

    async def _open_next(self, room: Room):
        if room.status == OPEN or room.status == FINISHED:
            return
        nxt = room.pos + 1
        if nxt > len(room.questions):
            await self._finish(room)
            return
        q = room.questions[nxt - 1]
        room.pos, room.status = nxt, OPEN
        room.started_ms = now_ms()
        room.deadline_ms = room.started_ms + q["time_limit_sec"] * 1000
        room.cur_answers = {}
        await persist_state(room)                      # checkpoint BEFORE telling anyone
        await connections.broadcast(room.id, m.dumps(m.question_msg(nxt, len(room.questions), q, room.deadline_ms)))
        room.close_task = asyncio.create_task(self._auto_close(room, nxt))

    async def _auto_close(self, room: Room, pos: int):
        try:
            delay = (room.deadline_ms + config.GRACE_MS - now_ms()) / 1000
            await asyncio.sleep(max(0, delay))
            await self.close_question(room, pos)
        except asyncio.CancelledError:
            pass
        except Exception:
            log.exception("auto close failed")

    async def _close(self, room: Room, expected_pos: int | None = None):
        if room.status != OPEN or (expected_pos is not None and room.pos != expected_pos):
            return
        room.status = CLOSED                           # new answers are rejected from here on
        task = room.close_task
        if task and task is not asyncio.current_task():
            task.cancel()
        for _ in range(150):                           # wait (max ~3 s) for writes already started
            if room.inflight == 0:
                break
            await asyncio.sleep(0.02)

        refresh_results(room)                          # the one and only sort for this question
        await persist_state(room)

        q = room.question
        total = len(room.players)
        texts = {}
        for pid in room.players:
            score, rank = room.results[pid]
            a = room.cur_answers.get(pid)
            texts[pid] = m.dumps({
                "t": m.CLOSED, "q": room.pos, "sc": score, "rk": rank, "n": total,
                "ok": a["ok"] if a else None, "pts": a["pts"] if a else 0,
                "ans": a["o"] if a else None, "co": q["correct_option"],
            })
        await connections.send_to_students(room.id, texts)
        await connections.broadcast(room.id, m.dumps({"t": m.LEADERBOARD, "q": room.pos, "top": room.top}))

    async def _finish(self, room: Room):
        if room.status == FINISHED:
            return
        if not room.results:
            refresh_results(room)
        room.status = FINISHED
        await persist_state(room)
        await connections.broadcast(room.id, m.dumps({"t": m.END, "top": room.top}))

    # ---------- after a backend restart ----------
    async def after_recovery(self, room: Room):
        if room.status == OPEN:
            refresh_results(room, exclude_current=True)   # scores as of the last closed question
            if now_ms() >= room.deadline_ms + config.GRACE_MS:
                await self.close_question(room, room.pos)
            else:
                room.close_task = asyncio.create_task(self._auto_close(room, room.pos))
        elif room.status in (CLOSED, FINISHED):
            refresh_results(room)


manager = RoomManager()
