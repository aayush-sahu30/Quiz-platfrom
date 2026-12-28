"""Rebuild live state from the database after the backend restarts."""
import logging

from .manager import load_questions
from .state import Player, Room, dt_to_ms

log = logging.getLogger("quiz.recovery")


async def recover_rooms(pool, manager):
    async with pool.acquire() as conn:
        rooms = await conn.fetch(
            """SELECT * FROM room
               WHERE status <> 'finished' OR created_at > now() - interval '1 day'"""
        )
        for r in rooms:
            room = Room(
                id=r["id"], code=r["code"], quiz_id=r["quiz_id"],
                questions=await load_questions(conn, r["quiz_id"]),
                status=r["status"], pos=r["current_pos"],
                started_ms=dt_to_ms(r["question_started_at"]),
                deadline_ms=dt_to_ms(r["question_deadline"]),
            )
            for p in await conn.fetch(
                "SELECT id, name, roll_no, score, total_time_ms FROM participant WHERE room_id=$1", room.id
            ):
                room.players[p["id"]] = Player(p["id"], p["name"], p["roll_no"], p["score"], p["total_time_ms"])
            if room.question:
                for a in await conn.fetch(
                    """SELECT participant_id, submission_id, chosen_option, is_correct,
                              points_awarded, response_ms
                       FROM answer WHERE room_id=$1 AND question_id=$2""",
                    room.id, room.question["id"],
                ):
                    room.cur_answers[a["participant_id"]] = {
                        "sid": str(a["submission_id"]), "o": a["chosen_option"], "ok": a["is_correct"],
                        "pts": a["points_awarded"], "ms": a["response_ms"] if a["is_correct"] else 0,
                    }
            manager.add(room)
    for room in list(manager.by_id.values()):
        await manager.after_recovery(room)
    log.info("recovered %d room(s)", len(manager.by_id))
