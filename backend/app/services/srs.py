"""Deterministic SM-2 spaced-repetition scheduling.

The function is pure: it takes the card's current state plus a review quality
and returns the next state. Persistence and review logging belong to the
router, which keeps the algorithm trivial to unit-test and safe to re-run.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

MIN_EASE_FACTOR = 1.3


@dataclass(frozen=True, slots=True)
class SM2Result:
    ease_factor: float
    interval_days: int
    repetitions: int
    next_review_at: datetime


def calculate_sm2(
    ease_factor: float,
    interval_days: int,
    repetitions: int,
    quality: int,
    now: datetime,
) -> SM2Result:
    """Advance one SM-2 review.

    ``quality`` is 0 (blackout) to 5 (perfect recall). Ratings below 3 are a
    lapse: the card restarts at one day and loses its repetition streak.
    """
    if isinstance(quality, bool) or not isinstance(quality, int):
        raise ValueError("quality must be an integer between 0 and 5")
    if quality < 0 or quality > 5:
        raise ValueError("quality must be between 0 and 5")

    if quality < 3:
        new_repetitions = 0
        new_interval = 1
    else:
        if repetitions == 0:
            new_interval = 1
        elif repetitions == 1:
            new_interval = 6
        else:
            new_interval = round(interval_days * ease_factor)
        new_repetitions = repetitions + 1

    penalty = 5 - quality
    new_ease = max(
        MIN_EASE_FACTOR,
        ease_factor + (0.1 - penalty * (0.08 + penalty * 0.02)),
    )

    return SM2Result(
        ease_factor=new_ease,
        interval_days=new_interval,
        repetitions=new_repetitions,
        next_review_at=now + timedelta(days=new_interval),
    )
