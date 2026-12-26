"""Rows for the advice a decision was made on: always labelled, never a review."""

from collections.abc import Callable
from dataclasses import dataclass

from etat_major.records import Decision

MAX_ROWS = 20


@dataclass(frozen=True)
class CheckRow:
    ref: str
    result: str
    checked_by: str  # ai | person: an agent's check is never a review
    checked_on: str | None
    quote: str | None


@dataclass(frozen=True)
class AdviceRow:
    provenance: str
    recommendation: str
    against: tuple[str, ...]
    changed: str
    would_change: str
    checks: tuple[CheckRow, ...]
    followed: bool  # an agent wrote the choice and reasons, and the person agreed


def advice_row(decision: Decision, text: Callable[..., str]) -> AdviceRow | None:
    """The advice behind a decision, passed through the page's own redaction."""
    advice = decision.advice
    if advice is None:
        return None
    return AdviceRow(
        advice.provenance,
        advice.recommendation,
        tuple(text(item, multiline=True) for item in advice.against[:MAX_ROWS]),
        text(advice.changed, multiline=True),
        text(advice.would_change, multiline=True),
        tuple(
            CheckRow(
                text(str(check.finding)),
                check.result,
                check.checked_by,
                check.checked_on.isoformat() if check.checked_on else None,
                text(check.quote, multiline=True) if check.quote else None,
            )
            for check in advice.checks[:MAX_ROWS]
        ),
        decision.follows_advice,
    )
