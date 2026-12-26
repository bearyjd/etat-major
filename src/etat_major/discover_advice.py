"""Rows for the advice a decision was made on: always labelled, never a review."""

from collections.abc import Callable
from dataclasses import dataclass

from etat_major.records import Advice

MAX_ROWS = 20


@dataclass(frozen=True)
class CheckRow:
    ref: str
    result: str
    checked_by: str  # ai | person: an agent's check is never a review
    quote: str | None


@dataclass(frozen=True)
class AdviceRow:
    provenance: str
    recommendation: str
    against: tuple[str, ...]
    changed: str
    would_change: str
    checks: tuple[CheckRow, ...]


def advice_row(advice: Advice | None, text: Callable[..., str]) -> AdviceRow | None:
    """The advice behind a decision, passed through the page's own redaction."""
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
                text(check.quote, multiline=True) if check.quote else None,
            )
            for check in advice.checks[:MAX_ROWS]
        ),
    )
