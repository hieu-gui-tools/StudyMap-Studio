"""FSRS v4.5 Spaced Repetition Scheduler for Flashcards."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta

from study_map_studio.database.base import utc_now


@dataclass(slots=True)
class FSRSCardState:
    fsrs_state: str  # new | learning | review | relearning
    stability: float
    difficulty: float
    reps: int
    lapses: int
    next_due_at: datetime
    interval_days: float


class FSRSScheduler:
    """Offline FSRS-inspired spaced repetition engine (ratings: 1=Again, 2=Hard, 3=Good, 4=Easy)."""

    INIT_STABILITY = {1: 0.4, 2: 1.2, 3: 3.0, 4: 6.0}
    INIT_DIFFICULTY = {1: 7.2, 2: 6.0, 3: 5.0, 4: 3.8}

    @classmethod
    def schedule(
        cls,
        *,
        rating: int,
        fsrs_state: str,
        stability: float,
        difficulty: float,
        reps: int,
        lapses: int,
        now: datetime | None = None,
    ) -> FSRSCardState:
        rating = max(1, min(4, int(rating)))
        cur_time = now or utc_now()

        if reps == 0 or stability <= 0.0:
            new_s = cls.INIT_STABILITY[rating]
            new_d = cls.INIT_DIFFICULTY[rating]
            new_reps = 1
            new_lapses = lapses + (1 if rating == 1 else 0)
            new_state = "learning" if rating <= 2 else "review"
            interval_days = 0.007 if rating == 1 else new_s  # ~10 min if Again
        else:
            # Update difficulty toward rating anchor
            d_delta = {1: 1.1, 2: 0.35, 3: -0.15, 4: -0.6}[rating]
            new_d = max(1.0, min(10.0, difficulty + d_delta))

            if rating == 1:
                new_lapses = lapses + 1
                new_s = max(0.3, stability * 0.35)
                new_state = "relearning"
                interval_days = 0.007  # ~10 min
            else:
                new_lapses = lapses
                factor_map = {2: 1.25, 3: 2.15, 4: 2.95}
                diff_penalty = max(0.65, 1.35 - (new_d * 0.055))
                growth = factor_map[rating] * diff_penalty * (1.0 + math.log1p(stability) * 0.15)
                new_s = max(1.0, min(3650.0, stability * growth))
                new_state = "review"
                interval_days = max(1.0, round(new_s, 1))
            new_reps = reps + 1

        next_due = cur_time + timedelta(days=interval_days)
        return FSRSCardState(
            fsrs_state=new_state,
            stability=round(new_s, 3),
            difficulty=round(new_d, 2),
            reps=new_reps,
            lapses=new_lapses,
            next_due_at=next_due,
            interval_days=interval_days,
        )

    @classmethod
    def preview_interval_label(
        cls,
        *,
        rating: int,
        fsrs_state: str,
        stability: float,
        difficulty: float,
        reps: int,
        lapses: int,
    ) -> str:
        res = cls.schedule(
            rating=rating,
            fsrs_state=fsrs_state,
            stability=stability,
            difficulty=difficulty,
            reps=reps,
            lapses=lapses,
        )
        if res.interval_days < 0.05:
            return "10 phút"
        if res.interval_days < 1.0:
            hrs = max(1, int(round(res.interval_days * 24)))
            return f"{hrs} giờ"
        days = int(round(res.interval_days))
        if days >= 30:
            months = round(days / 30.0, 1)
            return f"{months} tháng"
        return f"{days} ngày"
