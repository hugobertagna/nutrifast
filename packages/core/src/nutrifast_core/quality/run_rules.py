"""Run-level circuit breaker (PLAN.md §8.2)."""

from __future__ import annotations

from dataclasses import dataclass

from nutrifast_core.models import RunStatus

MIN_COUNT_RATIO = 0.70
MAX_CHANGED_RATIO = 0.20
MAX_ERROR_RATIO = 0.10


@dataclass(frozen=True, slots=True)
class RunStats:
    """Counters used to decide whether a run can be published.

    ``n_parsed`` and ``n_rejected`` count nutrition rows; ``n_changed`` counts current rows whose
    values changed; ``n_existing`` counts current rows that existed before the run.
    """

    n_parsed: int
    n_rejected: int
    n_changed: int
    n_existing: int
    previous_success_parsed: int | None


def decide_run_status(stats: RunStats) -> tuple[RunStatus, str | None]:
    """Return the run status and, when not a plain success, the reason."""
    if stats.n_parsed == 0:
        return RunStatus.FAILED, "no nutrition row parsed"
    previous = stats.previous_success_parsed
    if previous and stats.n_parsed < MIN_COUNT_RATIO * previous:
        return RunStatus.SUSPECT, f"parsed {stats.n_parsed} rows, previous success had {previous}"
    if stats.n_existing and stats.n_changed > MAX_CHANGED_RATIO * stats.n_existing:
        return (
            RunStatus.SUSPECT,
            f"{stats.n_changed}/{stats.n_existing} existing rows changed (> {MAX_CHANGED_RATIO:.0%})",
        )
    if stats.n_rejected > MAX_ERROR_RATIO * stats.n_parsed:
        return (
            RunStatus.PARTIAL,
            f"{stats.n_rejected}/{stats.n_parsed} rows rejected by quality rules",
        )
    return RunStatus.SUCCESS, None


PUBLISHABLE = frozenset({RunStatus.SUCCESS, RunStatus.PARTIAL})
"""Statuses whose valid rows are loaded."""
