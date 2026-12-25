from app.rooms.state import CLOSED, OPEN, Room
from app.ws.resume import welcome


def make_room(status):
    q = {"id": 10, "body": "2+2?", "options": ["3", "4"], "correct_option": 1,
         "points": 10, "time_limit_sec": 30}
    room = Room(id=1, code="ABC234", quiz_id=1, questions=[q])
    room.status, room.pos, room.started_ms, room.deadline_ms = status, 1, 1_000, 31_000
    room.results = {7: (40, 3)}                      # score and rank as of the LAST closed question
    room.cur_answers = {7: {"sid": "s", "o": 0, "ok": False, "pts": 0, "ms": 0}}
    return room


def test_open_question_gives_state_but_no_answer_key_or_result():
    msg = welcome(make_room(OPEN), 7)
    assert msg["b"] == "2+2?" and msg["o"] == ["3", "4"] and msg["dl"] == 31_000
    assert msg["ans"] == 0                            # the locked answer is restored
    assert msg["sc"] == 40 and msg["rk"] == 3         # old totals only
    for secret in ("co", "ok", "pts", "top"):
        assert secret not in msg


def test_student_who_has_not_answered_gets_null():
    assert welcome(make_room(OPEN), 99)["ans"] is None


def test_after_close_the_result_is_revealed():
    msg = welcome(make_room(CLOSED), 7)
    assert msg["co"] == 1 and msg["ok"] is False and msg["ans"] == 0
