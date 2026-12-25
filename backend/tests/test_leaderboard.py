from app.leaderboard.builder import refresh_results, snapshot
from app.rooms.state import Player, Room


def make_room(rows):
    room = Room(id=1, code="ABC234", quiz_id=1, questions=[])
    for pid, (name, score, time_ms) in enumerate(rows, 1):
        room.players[pid] = Player(pid, name, f"R{pid}", score, time_ms)
    return room


def test_orders_by_score_then_time_then_id():
    room = make_room([("A", 10, 500), ("B", 20, 900), ("C", 10, 300), ("D", 10, 300)])
    top, ranks, _ = snapshot(room)
    assert [n for n, _ in top] == ["B", "C", "D", "A"]
    assert ranks == {2: 1, 3: 2, 4: 3, 1: 4}


def test_top_is_capped_at_20_but_everyone_gets_a_rank():
    room = make_room([(f"P{i}", i, 0) for i in range(1, 31)])
    refresh_results(room)
    assert len(room.top) == 20
    assert room.top[0] == ["P30", 30]
    assert len(room.results) == 30 and room.results[1] == (1, 30)


def test_exclude_current_hides_open_question_points():
    room = make_room([("A", 25, 4000), ("B", 20, 3000)])
    room.cur_answers[1] = {"sid": "x", "o": 1, "ok": True, "pts": 15, "ms": 1000}
    top, ranks, scores = snapshot(room, exclude_current=True)
    assert scores[1] == 10 and ranks[2] == 1        # A's open-question points are not counted
