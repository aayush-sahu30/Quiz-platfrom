"""Answer handling: cheap in-memory checks first, then one DB transaction.

ACK codes sent to the student (never says whether the answer was correct):
  ok       saved
  dup      same submission id seen before (a retry)
  already  this student already answered this question; the first answer stays final
  late     question not open, wrong question number, or past deadline + grace
  bad      option index out of range
  err      database problem; the client retries with the same submission id

IMPORTANT: a question can close WHILE this write is still in flight (the admin can close
early, or the deadline can pass). room.cur_answers is replaced with a brand-new dict object
every time a question opens (see rooms/manager.py). If we read `room.cur_answers` again
AFTER our database await, we could be writing into the NEXT question's dict instead of the
one this answer actually belongs to. So we capture the dict by reference up front, before
any await, and write into that captured reference only. room.inflight (also read/written
only synchronously) lets _close() wait for writes like this one to finish before it ranks.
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


def _apply_to_memory(answers: dict, player, sid_text: str, option: int, correct: bool, pts: int, resp_ms: int):
    """Mirrors a DB-saved answer into memory, if it is not already there.

    Used both for a fresh "ok" save and to repair memory when a write is reported as a
    duplicate or already-answered but, for some reason (a crash between commit and this
    line on an earlier attempt), never made it into the in-memory score.

    sid_text MUST be the real submission id of the SAVED row (not just whichever request
    happened to trigger this call) — an earlier version of this function hardcoded "sid": None
    here. precheck() relies on this dict's "sid" to tell a genuine retry (same submission id,
    should return "dup") apart from a second, different answer attempt (should return
    "already"); with "sid" always None, no resend could ever match it, so every single retry
    was silently misreported as "already" instead of "dup" once this function had run once for
    that student and question.
    """
    if player.id in answers:
        return
    counted_ms = resp_ms if correct else 0
    answers[player.id] = {"sid": sid_text, "o": option, "ok": correct, "pts": pts, "ms": counted_ms}
    player.score += pts
    player.time_ms += counted_ms


async def submit_answer(pool, room, player, sid, qpos: int, option: int) -> str:
    sid_text = str(sid)
    now = now_ms()
    early = precheck(room, player.id, sid_text, qpos, option, now)
    if early:
        return early

    q = room.question
    answers = room.cur_answers          # captured BEFORE any await — see module docstring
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
                    saved = await conn.fetchrow(
                        """SELECT submission_id, chosen_option, is_correct, points_awarded, response_ms
                           FROM answer WHERE participant_id=$1 AND question_id=$2""",
                        player.id, q["id"],
                    )
                    if saved is None:
                        # Should not happen (the conflict came from somewhere), but never lose an ack.
                        return "err"
                    saved_sid = str(saved["submission_id"])
                    code = "dup" if saved_sid == sid_text else "already"
                    # Reconcile memory in case an earlier attempt committed but never updated it
                    # (e.g. the process was killed between the commit and the line below).
                    _apply_to_memory(answers, player, saved_sid, saved["chosen_option"], saved["is_correct"],
                                      saved["points_awarded"], saved["response_ms"])
                    return code
                await conn.execute(
                    """UPDATE participant
                       SET score = score + $1, total_time_ms = total_time_ms + $2, last_seen = now()
                       WHERE id = $3""",
                    pts, counted_ms, player.id,
                )
        # Committed: now update memory (the SAME dict captured above). This path and the
        # duplicate-reconciliation path above both go through the same guarded helper, so
        # whichever of them actually runs first for this student+question "wins" and the
        # other becomes a safe no-op — rather than this path unconditionally adding points a
        # second time if a genuinely concurrent resend's own reconciliation happened to run in
        # the narrow window between this transaction's commit and this exact line.
        _apply_to_memory(answers, player, sid_text, option, correct, pts, resp_ms)
        return "ok"
    except Exception:
        log.exception("answer write failed")
        return "err"
    finally:
        room.inflight -= 1
