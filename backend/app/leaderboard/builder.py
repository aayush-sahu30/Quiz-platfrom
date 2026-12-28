"""Builds the Top-N snapshot. Runs once per closed question, never while a question is open.

Ranking: higher score first, then lower total response time (correct answers), then lower id.
"""
from .. import config


def snapshot(room, exclude_current: bool = False):
    """Sort once. Returns (top, ranks, scores).

    exclude_current=True removes the open question's points, so a restart in the middle of a
    question cannot leak who already answered correctly.
    """
    rows = []
    for p in room.players.values():
        score, time_ms = p.score, p.time_ms
        if exclude_current:
            a = room.cur_answers.get(p.id)
            if a:
                score -= a["pts"]
                time_ms -= a["ms"]
        rows.append((-score, time_ms, p.id, p.name, score))
    rows.sort()
    top = [[r[3], r[4]] for r in rows[: config.TOP_N]]
    ranks = {r[2]: i + 1 for i, r in enumerate(rows)}
    scores = {r[2]: r[4] for r in rows}
    return top, ranks, scores


def refresh_results(room, exclude_current: bool = False):
    """Store the snapshot on the room: room.top and room.results[pid] = (score, rank)."""
    top, ranks, scores = snapshot(room, exclude_current)
    room.top = top
    room.results = {pid: (scores[pid], ranks[pid]) for pid in scores}
