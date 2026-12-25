from app import config
from app.rooms.state import CLOSED, OPEN, Room
from app.scoring.points import award
from app.scoring.submit import precheck


def make_room():
    q = {"id": 10, "body": "2+2?", "options": ["3", "4", "5", "6"],
         "correct_option": 1, "points": 10, "time_limit_sec": 30}
    room = Room(id=1, code="ABC234", quiz_id=1, questions=[q])
    room.status, room.pos, room.started_ms, room.deadline_ms = OPEN, 1, 1_000, 31_000
    return room


def test_accepts_answer_inside_window():
    assert precheck(make_room(), 1, "s1", 1, 1, now=20_000) is None


def test_accepts_answer_inside_grace_but_not_after():
    room = make_room()
    assert precheck(room, 1, "s1", 1, 1, now=31_000 + config.GRACE_MS) is None
    assert precheck(room, 1, "s1", 1, 1, now=31_000 + config.GRACE_MS + 1) == "late"


def test_rejects_when_question_closed_or_wrong_number():
    room = make_room()
    assert precheck(room, 1, "s1", 2, 1, now=5_000) == "late"
    room.status = CLOSED
    assert precheck(room, 1, "s1", 1, 1, now=5_000) == "late"


def test_rejects_bad_option_index():
    room = make_room()
    assert precheck(room, 1, "s1", 1, 4, now=5_000) == "bad"
    assert precheck(room, 1, "s1", 1, -1, now=5_000) == "bad"


def test_first_answer_is_final():
    room = make_room()
    room.cur_answers[1] = {"sid": "s1", "o": 0, "ok": False, "pts": 0, "ms": 0}
    assert precheck(room, 1, "s1", 1, 0, now=5_000) == "dup"       # same submission id: a retry
    assert precheck(room, 1, "s2", 1, 1, now=5_000) == "already"   # different id/option: refused
    assert precheck(room, 2, "s3", 1, 1, now=5_000) is None        # another student is unaffected


def test_points():
    assert award(10, False, 20_000, 30_000) == 0
    fast = award(10, True, 30_000, 30_000)
    slow = award(10, True, 0, 30_000)
    assert fast == 15 and slow == 10
