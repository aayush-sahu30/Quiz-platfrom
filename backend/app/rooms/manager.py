"""Room manager: live in-memory state and the question lifecycle.

lobby -> open -> closed -> open -> ... -> finished
Scores and leaderboards are only produced when a question closes.

Two correctness guarantees added after a security/architecture review:

1. Every place that reads or mutates room.players (joining, and the per-student loop when a
   question closes) goes through room.lock, so a student joining at the exact moment a
   question closes can never see a half-built room.players dict and crash with KeyError.
2. A state transition (opening, closing, or finishing a question) changes memory FIRST and
   then checkpoints to the database. If the checkpoint fails (a brief database hiccup), we
   roll memory back to what it was, so the room never gets stuck "open" with nothing sent,
   or stuck unable to finish. The caller (the admin action) can simply try again.
"""
import asyncio
import hashlib
import logging
import secrets

from .. import config, db
from ..leaderboard.builder import refresh_results
from ..ws import messages as m
from ..ws.connections import connections
from .state import CLOSED, FINISHED, LOBBY, OPEN, Player, Room, ms_to_dt, now_ms


def secret_fingerprint(secret: str | None) -> str | None:
    """A short, one-way fingerprint of a join_secret, safe to embed in a signed token (the
    raw secret itself never needs to leave the server or the student's own device)."""
    if not secret:
        return None
    return hashlib.sha256(secret.encode()).hexdigest()[:16]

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
    """Checkpoint so a restarted backend knows where the quiz was. Can raise."""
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

    async def join(self, pool, code: str, name: str, roll_no: str, rejoin_secret: str | None = None):
        """Returns (room, player, join_secret) on success.

        Returns (None, None, None) if the room doesn't exist or has finished,
        (None, None, "full") if the room has reached its participant cap — a DIFFERENT signal
        from "not found" now, because a script that fills a room with fake joins used to make
        real students see the exact same "room not found" message as a genuine typo, sending
        anyone troubleshooting it looking in the wrong place — and (None, None, "claimed") if
        this roll number already belongs to someone else's session and the caller did not
        present the matching secret.
        """
        room = self.get_by_code(code)
        if room is None or room.status == FINISHED:
            return None, None, None
        if roll_no not in {p.roll_no for p in room.players.values()} and len(room.players) >= config.MAX_PLAYERS_PER_ROOM:
            return None, None, "full"

        fresh_secret = secrets.token_hex(16)
        row = await pool.fetchrow(
            """INSERT INTO participant (room_id, roll_no, name, join_secret)
               VALUES ($1,$2,$3,$4) ON CONFLICT (room_id, roll_no) DO NOTHING
               RETURNING id, score, total_time_ms, join_secret""",
            room.id, roll_no, name, fresh_secret,
        )
        if row is None:  # the roll number already has a row in this room
            existing = await pool.fetchrow(
                "SELECT id, score, total_time_ms, join_secret FROM participant WHERE room_id=$1 AND roll_no=$2",
                room.id, roll_no,
            )
            if existing["join_secret"] and existing["join_secret"] != rejoin_secret:
                return None, None, "claimed"
            # Correct secret, or a row created before this protection existed: let it
            # through, and make sure it is protected going forward.
            secret_to_keep = existing["join_secret"] or fresh_secret
            row = await pool.fetchrow(
                """UPDATE participant SET name=$1, last_seen=now(), join_secret=$2
                   WHERE id=$3 RETURNING id, score, total_time_ms, join_secret""",
                name, secret_to_keep, existing["id"],
            )

        async with room.lock:   # the only place room.players is mutated
            player = room.players.get(row["id"])
            if player is None:
                player = Player(id=row["id"], name=name, roll_no=roll_no,
                                score=row["score"], time_ms=row["total_time_ms"])
                room.players[player.id] = player
            player.name = name
            # Keep the in-memory fingerprint in step with the database. This also RE-PROTECTS
            # a player whose secret an admin cleared (see reset_participant_secret): the next
            # real join sets a fresh fingerprint, so any OLD token (carrying the OLD
            # fingerprint, or none) stops matching from this point on.
            player.secret_fp = secret_fingerprint(row["join_secret"])
        return room, player, row["join_secret"]

    # ---------- admin actions ----------
    async def handle_admin(self, room: Room, action: str):
        ok = True
        if action == "start" and room.status == LOBBY:
            ok = await self.open_next(room)
        elif action == "next" and room.status == CLOSED:
            ok = await self.open_next(room)
        elif action == "close" and room.status == OPEN:
            ok = await self.close_question(room)
        elif action == "end":
            ok = await self.finish(room)
        await connections.send_admins(room.id, m.dumps(self.admin_state(room, err=None if ok else "save_failed")))

    def admin_state(self, room: Room, err: str | None = None) -> dict:
        out = {"t": m.ADMIN_STATE, "code": room.code, "st": room.status, "pos": room.pos,
               "n": len(room.questions), "players": len(room.players),
               "online": connections.count(room.id), "dl": room.deadline_ms, "top": room.top}
        if err:
            out["err"] = err
        return out

    # ---------- lifecycle (public methods take the room lock; each returns True on success) ----------
    async def open_next(self, room: Room) -> bool:
        async with room.lock:
            return await self._open_next(room)

    async def close_question(self, room: Room, expected_pos: int | None = None) -> bool:
        async with room.lock:
            return await self._close(room, expected_pos)

    async def finish(self, room: Room) -> bool:
        async with room.lock:
            if not await self._close(room):
                return False
            return await self._finish(room)

    async def _checkpoint_or_rollback(self, room: Room, snapshot: tuple) -> bool:
        try:
            await persist_state(room)
            return True
        except Exception:
            log.exception("checkpoint failed for room %s; rolling back in-memory state", room.code)
            room.status, room.pos, room.started_ms, room.deadline_ms = snapshot
            return False

    async def _open_next(self, room: Room) -> bool:
        if room.status == OPEN or room.status == FINISHED:
            return True
        nxt = room.pos + 1
        if nxt > len(room.questions):
            return await self._finish(room)

        snapshot = (room.status, room.pos, room.started_ms, room.deadline_ms)
        prev_answers = room.cur_answers
        q = room.questions[nxt - 1]
        room.pos, room.status = nxt, OPEN
        room.started_ms = now_ms()
        room.deadline_ms = room.started_ms + q["time_limit_sec"] * 1000
        room.cur_answers = {}

        if not await self._checkpoint_or_rollback(room, snapshot):
            room.cur_answers = prev_answers   # undo this half of the change too
            return False

        await connections.broadcast(room.id, m.dumps(m.question_msg(nxt, len(room.questions), q, room.deadline_ms)))
        room.close_task = asyncio.create_task(self._auto_close(room, nxt))
        return True

    async def _auto_close(self, room: Room, pos: int):
        """Closes a question automatically when its deadline passes.

        Unlike an admin pressing a button (handle_admin), nothing was watching this task to
        notice if it failed. A single checkpoint failure used to end the task right there:
        the room stayed OPEN (correctly rolled back, so nothing was shown as sent), but with
        no further attempt to close it and no message telling the admin why, until they
        happened to press a button themselves — which could be minutes into "Time is up"
        with students stuck looking at a dead countdown. This now retries on a short delay
        until it succeeds, the question moves on for some other reason, or the task is
        cancelled, and it tells the admin page about each failed attempt as it happens.
        """
        try:
            delay = (room.deadline_ms + config.GRACE_MS - now_ms()) / 1000
            await asyncio.sleep(max(0, delay))
            while True:
                ok = await self.close_question(room, pos)
                if ok or room.status != OPEN or room.pos != pos:
                    break
                await connections.send_admins(room.id, m.dumps(self.admin_state(room, err="save_failed")))
                await asyncio.sleep(2)
        except asyncio.CancelledError:
            pass
        except Exception:
            log.exception("auto close failed")

    async def _close(self, room: Room, expected_pos: int | None = None) -> bool:
        if room.status != OPEN or (expected_pos is not None and room.pos != expected_pos):
            return True   # nothing to do is not a failure
        snapshot = (room.status, room.pos, room.started_ms, room.deadline_ms)
        room.status = CLOSED                           # new answers are rejected from here on
        task = room.close_task
        if task and task is not asyncio.current_task():
            task.cancel()
        for _ in range(150):                           # wait (max ~3 s) for writes already started
            if room.inflight == 0:
                break
            await asyncio.sleep(0.02)

        refresh_results(room)                          # the one and only sort for this question

        if not await self._checkpoint_or_rollback(room, snapshot):
            return False   # room.status is back to OPEN; admin can press Close again

        q = room.question
        total = len(room.results)                       # exactly the players refresh_results saw
        texts = {}
        for pid, (score, rank) in room.results.items():  # never room.players: see module docstring
            a = room.cur_answers.get(pid)
            texts[pid] = m.dumps({
                "t": m.CLOSED, "q": room.pos, "sc": score, "rk": rank, "n": total,
                "ok": a["ok"] if a else None, "pts": a["pts"] if a else 0,
                "ans": a["o"] if a else None, "co": q["correct_option"],
                "b": q["body"], "o": q["options"],   # so a reconnecting student never shows a stale question
            })
        await connections.send_to_students(room.id, texts)
        await connections.broadcast(room.id, m.dumps({"t": m.LEADERBOARD, "q": room.pos, "top": room.top}))
        return True

    async def _finish(self, room: Room) -> bool:
        if room.status == FINISHED:
            return True
        snapshot = (room.status, room.pos, room.started_ms, room.deadline_ms)
        refresh_results(room)                            # always recompute: a write that finished
                                                          # after _close's wait window must still count
        room.status = FINISHED
        if not await self._checkpoint_or_rollback(room, snapshot):
            return False
        await connections.broadcast(room.id, m.dumps({"t": m.END, "top": room.top}))
        return True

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
