"""Plain data classes for live room state, plus small time helpers."""
import asyncio
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone

LOBBY, OPEN, CLOSED, FINISHED = "lobby", "open", "closed", "finished"


def now_ms() -> int:
    return int(time.time() * 1000)


def ms_to_dt(ms: int):
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc) if ms else None


def dt_to_ms(dt) -> int:
    return int(dt.timestamp() * 1000) if dt else 0


@dataclass
class Player:
    id: int
    name: str
    roll_no: str
    score: int = 0
    time_ms: int = 0   # total response time of correct answers (tie-break)
    # A short fingerprint of this participant's CURRENT join_secret (see rooms/manager.join
    # and api/admin.reset_participant_secret). Embedded in every token issued for this
    # participant; checked on every WebSocket connect. When an admin resets a student's
    # session, this is cleared immediately so an already-issued token for the OLD device stops
    # working right away, rather than merely being unable to rejoin later while still able to
    # reconnect with its old token for up to 12 hours.
    secret_fp: str | None = None


@dataclass
class Room:
    id: int
    code: str
    quiz_id: int
    questions: list                      # dicts incl. correct_option (never sent to browsers)
    status: str = LOBBY
    pos: int = 0                         # 1-based number of the current question, 0 = none yet
    started_ms: int = 0
    deadline_ms: int = 0
    players: dict = field(default_factory=dict)       # participant id -> Player
    cur_answers: dict = field(default_factory=dict)   # participant id -> answer of CURRENT question
    results: dict = field(default_factory=dict)       # participant id -> (score, rank) at last close
    top: list = field(default_factory=list)           # last Top-N snapshot [[name, score], ...]
    inflight: int = 0                                 # answer writes still in progress
    close_task: asyncio.Task | None = None
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    @property
    def question(self):
        return self.questions[self.pos - 1] if 0 < self.pos <= len(self.questions) else None
