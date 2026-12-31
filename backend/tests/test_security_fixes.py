"""Tests for the fixes made after the architecture/security review (Dec 2026):

1. join() no longer races with a closing question (room.lock around room.players).
2. A duplicate/already-answered DB result reconciles the in-memory score if it was missing.
3. A failed checkpoint during open/close/finish rolls the in-memory state back.
4. join() refuses to reclaim an existing roll number without the stored secret.
"""
import asyncio

import pytest

from app.rooms.manager import RoomManager
from app.rooms.state import CLOSED, FINISHED, LOBBY, OPEN, Player, Room, now_ms
from app.scoring.submit import _apply_to_memory


def make_room(open_question=True):
    q = {"id": 10, "body": "2+2?", "options": ["3", "4", "5", "6"],
         "correct_option": 1, "points": 10, "time_limit_sec": 30}
    room = Room(id=1, code="ABC234", quiz_id=1, questions=[q])
    if open_question:
        room.status, room.pos = OPEN, 1
        # submit_answer() reads the real wall clock (now_ms()), so the deadline must be real too.
        room.started_ms = now_ms()
        room.deadline_ms = room.started_ms + 30_000
    return room


# ---------- finding 3: reconciling a duplicate/already-answered reply into memory ----------

def test_apply_to_memory_fills_a_missing_score():
    answers = {}
    player = Player(id=7, name="Asha", roll_no="R7", score=0, time_ms=0)
    _apply_to_memory(answers, player, "sid-abc", option=1, correct=True, pts=15, resp_ms=2000)
    assert player.score == 15 and player.time_ms == 2000 and answers[7]["ok"] is True


def test_apply_to_memory_is_a_no_op_if_already_recorded():
    answers = {7: {"sid": "x", "o": 1, "ok": True, "pts": 15, "ms": 2000}}
    player = Player(id=7, name="Asha", roll_no="R7", score=15, time_ms=2000)
    _apply_to_memory(answers, player, "sid-abc", option=1, correct=True, pts=15, resp_ms=2000)
    assert player.score == 15   # not double-applied


def test_apply_to_memory_stores_the_real_submission_id_not_none():
    # Regression test for a real bug: an earlier version of _apply_to_memory hardcoded
    # "sid": None, so precheck()'s `prev["sid"] == sid` comparison could never match a real
    # resend, turning every retry of an already-saved answer into "already" instead of "dup".
    answers = {}
    player = Player(id=7, name="Asha", roll_no="R7", score=0, time_ms=0)
    _apply_to_memory(answers, player, "the-real-sid", option=1, correct=True, pts=15, resp_ms=2000)
    assert answers[7]["sid"] == "the-real-sid"


# ---------- finding 2: submit_answer must write into the dict captured at submit time ----------

@pytest.mark.asyncio
async def test_submit_answer_writes_into_the_question_it_was_answered_for(monkeypatch):
    from app import scoring

    room = make_room()
    player = Player(id=1, name="Ravi", roll_no="R1", score=0, time_ms=0)
    room.players[1] = player
    answers_for_q1 = room.cur_answers   # the exact dict object submit_answer should write into

    class FakeConn:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        def transaction(self):
            return self

        async def fetchrow(self, sql, *args):
            if "INSERT INTO answer" in sql:
                return {"id": 1}   # looks like a fresh insert succeeded
            raise AssertionError("should not be reached on a fresh insert")

        async def execute(self, sql, *args):
            return None

    class FakePool:
        def acquire(self):
            return FakeConn()

    async def slow_fetchrow(self_conn, sql, *args):
        await asyncio.sleep(0.05)   # simulate a save that takes a moment
        return {"id": 1}

    # Simulate a question transition happening WHILE the write above is "in flight": the
    # room moves on to a new question and gets a brand-new cur_answers dict object.
    async def submit_then_room_moves_on():
        task = asyncio.create_task(
            scoring.submit.submit_answer(FakePool(), room, player, "11111111-1111-1111-1111-111111111111", 1, 1)
        )
        await asyncio.sleep(0.01)
        room.cur_answers = {}          # a NEW dict, as rooms/manager.py does when opening next question
        return await task

    result = await submit_then_room_moves_on()
    assert result == "ok"
    # The answer must be in the dict captured when this question was answered, not the new one.
    assert 1 in answers_for_q1
    assert 1 not in room.cur_answers


class FakeParticipantTable:
    """A minimal in-memory stand-in for the `participant` table, matching the exact query
    shapes app.rooms.manager.join() issues, so tests exercise the REAL join() function end to
    end instead of only testing a hand-written substitute for part of what it does. An
    earlier version of this test file never called join() at all for the "join during a
    close" case — it directly poked room.players and only proved that ACQUIRING room.lock
    blocks correctly, which would keep passing even if a future change to join() itself
    stopped using the lock altogether."""

    def __init__(self):
        self.rows = {}   # (room_id, roll_no) -> dict(id, score, total_time_ms, join_secret)
        # Starts well above any hand-picked participant id used elsewhere in these tests
        # (e.g. the pre-seeded players 1-5 in the test below), so a genuinely NEW participant
        # can never collide with one of those — exactly as a real Postgres SERIAL column
        # never would, since those ids would already be taken in the real table too.
        self._next_id = 1000

    async def fetchrow(self, sql, *args):
        if "INSERT INTO participant" in sql:
            room_id, roll_no, name, join_secret = args
            key = (room_id, roll_no)
            if key in self.rows:
                return None   # ON CONFLICT DO NOTHING
            row = {"id": self._next_id, "score": 0, "total_time_ms": 0, "join_secret": join_secret}
            self.rows[key] = row
            self._next_id += 1
            return dict(row)
        if sql.strip().startswith("SELECT id, score, total_time_ms, join_secret"):
            room_id, roll_no = args
            row = self.rows.get((room_id, roll_no))
            return dict(row) if row else None
        if sql.strip().startswith("UPDATE participant SET name"):
            name, join_secret, pid = args
            for row in self.rows.values():
                if row["id"] == pid:
                    row["join_secret"] = join_secret
                    return dict(row)
        raise AssertionError(f"FakeParticipantTable does not know this query: {sql}")


# ---------- finding 1: join() must not race with a closing question ----------
# This now calls the REAL manager.join(), not a hand-rolled substitute for it.

@pytest.mark.asyncio
async def test_join_during_close_does_not_corrupt_room_players():
    room = make_room()
    for i in range(1, 6):
        room.players[i] = Player(id=i, name=f"P{i}", roll_no=f"R{i}", score=i, time_ms=0)
    room.id = 1

    manager = RoomManager()
    manager.add(room)
    fake_pool = FakeParticipantTable()

    async def fake_persist(_room):
        await asyncio.sleep(0.03)   # long enough for a concurrent join() to overlap

    import app.rooms.manager as mgr_module
    orig = mgr_module.persist_state
    mgr_module.persist_state = fake_persist
    try:
        close_task = asyncio.create_task(manager.close_question(room))
        await asyncio.sleep(0.005)   # let _close acquire room.lock and start waiting on inflight/persist
        joined_room, player, secret = await manager.join(fake_pool, room.code, "Late", "R99")
        assert joined_room is room and player.roll_no == "R99" and secret
        ok = await close_task
        assert ok is True
        # The late joiner must not appear in a leaderboard computed before they existed.
        assert player.id not in room.results
        assert len(room.players) == 6
    finally:
        mgr_module.persist_state = orig


# ---------- finding 6 / the review's own critique of this test file: a wrong secret must
# actually be rejected by the real join(), not assumed to work from reading the code ----------

@pytest.mark.asyncio
async def test_join_with_wrong_secret_is_rejected_and_correct_secret_is_accepted():
    room = make_room()
    room.id = 2
    manager = RoomManager()
    manager.add(room)
    fake_pool = FakeParticipantTable()

    first_room, first_player, secret = await manager.join(fake_pool, room.code, "Asha", "R1")
    assert first_room is room and secret

    attacker_room, attacker_player, flag = await manager.join(fake_pool, room.code, "Attacker", "R1")
    assert attacker_room is None and attacker_player is None and flag == "claimed"

    real_room, real_player, new_secret = await manager.join(fake_pool, room.code, "Asha", "R1", secret)
    assert real_room is room and real_player.id == first_player.id and new_secret == secret


# ---------- finding 4: a failed checkpoint rolls back, instead of leaving a stuck room ----------

@pytest.mark.asyncio
async def test_open_next_rolls_back_in_memory_state_if_the_checkpoint_fails():
    room = make_room(open_question=False)
    room.status, room.pos = LOBBY, 0
    manager = RoomManager()
    manager.add(room)

    import app.rooms.manager as mgr_module
    orig = mgr_module.persist_state

    async def failing_persist(_room):
        raise RuntimeError("database is unreachable")

    mgr_module.persist_state = failing_persist
    try:
        ok = await manager.open_next(room)
        assert ok is False
        assert room.status == LOBBY and room.pos == 0   # rolled back, not stuck "open"
    finally:
        mgr_module.persist_state = orig

    # Now the database is healthy again: the SAME admin action (press Start again) must work.
    mgr_module.persist_state = lambda _room: _noop()
    try:
        ok = await manager.open_next(room)
        assert ok is True and room.status == OPEN and room.pos == 1
    finally:
        mgr_module.persist_state = orig


async def _noop():
    return None


@pytest.mark.asyncio
async def test_finish_rolls_back_if_the_checkpoint_fails():
    room = make_room()
    room.players[1] = Player(id=1, name="Asha", roll_no="R1", score=10, time_ms=500)
    manager = RoomManager()
    manager.add(room)

    import app.rooms.manager as mgr_module
    orig = mgr_module.persist_state
    mgr_module.persist_state = lambda _r: _raise()
    try:
        ok = await manager._finish(room)
        assert ok is False
        assert room.status == OPEN   # not stuck "finished" with students never told
    finally:
        mgr_module.persist_state = orig


async def _raise():
    raise RuntimeError("database is unreachable")
