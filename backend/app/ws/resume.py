"""The welcome message, which doubles as full state recovery after a reconnect.

While a question is open it contains the question, the deadline and the student's locked
answer, but never scores, ranks or correctness (those would reveal who answered correctly).

IMPORTANT: the closed/finished branch also sends the question's body and options, not just
its correct_option index. A student who was disconnected for an entire question and only
reconnects after it has closed has no local copy of that question at all, so without this
the frontend would be tempted to reuse whatever question it last had on screen (the PREVIOUS
one) to show "the correct answer was option B: <wrong question's text>". Always sending the
question text here, and having the frontend use it instead of its own cached state, removes
that possibility entirely.
"""
from ..rooms.state import CLOSED, FINISHED, OPEN, now_ms
from . import messages as m


def welcome(room, pid: int) -> dict:
    score, rank = room.results.get(pid, (0, None))   # as of the last closed question
    out = {"t": m.WELCOME, "now": now_ms(), "st": room.status, "q": room.pos,
           "n": len(room.questions), "sc": score, "rk": rank}
    q = room.question
    answer = room.cur_answers.get(pid)
    if room.status == OPEN and q:
        out.update({"b": q["body"], "o": q["options"], "dl": room.deadline_ms,
                    "tl": q["time_limit_sec"] * 1000, "ans": answer["o"] if answer else None})
    elif room.status in (CLOSED, FINISHED) and q:
        out.update({"b": q["body"], "o": q["options"],   # the question this result belongs to
                    "ans": answer["o"] if answer else None,
                    "ok": answer["ok"] if answer else None,
                    "pts": answer["pts"] if answer else 0,
                    "co": q["correct_option"], "top": room.top})
    return out
