"""Scoring rules. Change them here only."""


def award(base_points: int, correct: bool, remaining_ms: int, limit_ms: int) -> int:
    """Wrong = 0. Correct = base points + up to 50% speed bonus."""
    if not correct:
        return 0
    fraction = 0.0 if limit_ms <= 0 else max(0.0, min(1.0, remaining_ms / limit_ms))
    return base_points + round(base_points * 0.5 * fraction)
