"""Answer handling: cheap in-memory checks first, then one DB transaction.

ACK codes sent to the student (never says whether the answer was correct):
  ok       saved
  dup      same submission id seen before (a retry)
  already  this student already answered this question; the first answer stays final
  late     question not open, wrong question number, or past deadline + grace
  bad      option index out of range
  err      database problem; the client retries with the same submission id
"""
import logging

from .. import config
from ..rooms.state import OPEN, now_ms
from . import points

log = logging.getLogger("quiz.submit")


def precheck(room, pid: int, sid: str, qpos: int, option: int, now: int):
    """Returns an ACK code if the answer must be rejected, or None if it may proceed."""
    if room.status != OPEN or qpos != room.pos or now > room.deadline_ms + config.GRACE_MS:
        return "late"
    if not (0 <= option < len(room.question["options"])):
        return "bad"
    prev = room.cur_answers.get(pid)
    if prev:
        return "dup" if prev["sid"] == sid else "already"
    return None


async def submit_answer(pool, room, player, sid, qpos: int, option: int) -> str:
    sid_text = str(sid)
    now = now_ms()
    early = precheck(room, player.id, sid_text, qpos, option, now)
    if early:
        return early

    q = room.question
    correct = option == q["correct_option"]
    pts = points.award(q["points"], correct, room.deadline_ms - now, q["time_limit_sec"] * 1000)
    resp_ms = max(0, now - room.started_ms)
    counted_ms = resp_ms if correct else 0

    room.inflight += 1   # lets the question close wait for writes that already started
    try:
        async with pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow(
                    """INSERT INTO answer (room_id, participant_id, question_id, submission_id,
                                           chosen_option, is_correct, points_awarded, response_ms)
                       VALUES ($1,$2,$3,$4,$5,$6,$7,$8)
                       ON CONFLICT DO NOTHING RETURNING id""",
                    room.id, player.id, q["id"], sid, option, correct, pts, resp_ms,
                )
                if row is None:  # unique(submission_id) or unique(participant, question) hit
                    seen = await conn.fetchval("SELECT 1 FROM answer WHERE submission_id=$1", sid)
                    return "dup" if seen else "already"
                await conn.execute(
                    """UPDATE participant
                       SET score = score + $1, total_time_ms = total_time_ms + $2, last_seen = now()
                       WHERE id = $3""",
                    pts, counted_ms, player.id,
                )
        # Committed: now update memory, then acknowledge.
        room.cur_answers[player.id] = {"sid": sid_text, "o": option, "ok": correct, "pts": pts, "ms": counted_ms}
        player.score += pts
        player.time_ms += counted_ms
        return "ok"
    except Exception:
        log.exception("answer write failed")
        return "err"
    finally:
        room.inflight -= 1
