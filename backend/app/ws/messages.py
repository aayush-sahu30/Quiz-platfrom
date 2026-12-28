"""WebSocket message contract. Keep frontend/src/lib/messages.js identical.

Student -> server:  {"t":"ans","sid":uuid,"q":1,"o":2}   {"t":"ping"}
Admin   -> server:  {"t":"adm","a":"start|next|close|end|state"}
Server  -> client:  hi (welcome) | q (question) | ack | cl (closed) | lb (leaderboard) | end | pong | adm_state
"""
import json

from ..rooms.state import now_ms  # re-exported for convenience

WELCOME, QUESTION, ACK, CLOSED = "hi", "q", "ack", "cl"
LEADERBOARD, END, PONG, ADMIN_STATE = "lb", "end", "pong", "adm_state"
ANSWER, PING, ADMIN = "ans", "ping", "adm"


def dumps(obj) -> str:
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False)


def question_msg(pos: int, total: int, q: dict, deadline_ms: int) -> dict:
    """Question as sent to browsers. Note: no correct_option."""
    return {
        "t": QUESTION, "q": pos, "n": total, "b": q["body"], "o": q["options"],
        "dl": deadline_ms, "tl": q["time_limit_sec"] * 1000, "now": now_ms(),
    }
