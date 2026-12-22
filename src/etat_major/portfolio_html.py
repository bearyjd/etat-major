"""Render the read-only portfolio page, bounded in rows and in size."""

from __future__ import annotations

from html import escape
from typing import TYPE_CHECKING

from etat_major.discover_html import LIMIT
from etat_major.planning_checkpoints import checkpoint_item
from etat_major.planning_html import _STYLE, _UPDATE_STYLE, _update_control
from etat_major.planning_markup import anchor, bullets, code, state

if TYPE_CHECKING:
    from etat_major.planning_html import SnapshotStatus
    from etat_major.planning_roadmap import MilestoneRow
    from etat_major.planning_view import PlanningView
    from etat_major.portfolio import BlockedTask, Portfolio, ProjectCard

_FULL, _BRIEF, _NAME_ONLY = range(3)
_NO_EVIDENCE = (
    '<p class="meta">Evidence is not configured for this project, so checkpoints that need a '
    "commit, pull request, check or release read unverified.</p>"
)
_SMALL = "left out to keep the page small."


def _more(count: int, noun: str) -> str:
    if not count:
        return ""
    return f'<p class="meta">{count} more {noun}{"" if count == 1 else "s"} not shown</p>'


def _milestone(row: MilestoneRow, detail: int) -> str:
    due = f" · Target {escape(row.target_date)}" if row.target_date else ""
    head = f"<p>{escape(row.title)} · {code(row.id)}{due}</p>"
    if detail != _FULL:
        return head
    if row.checkpoints:
        steps = bullets([checkpoint_item(step) for step in row.checkpoints])
    else:
        steps = '<p class="meta">No checkpoints, so no proof is named.</p>'
    return f"{head}<p>{escape(row.outcome)}</p>{steps}"


def _milestones(card: ProjectCard, detail: int) -> str:
    if not card.milestones and not card.omitted_milestones:
        if card.errors:
            return "<p>No milestones loaded. See the record errors.</p>"
        return "<p>No milestones recorded.</p>"
    parts = []
    for horizon in ("now", "next", "later"):
        rows = [_milestone(row, detail) for row in card.milestones if row.horizon == horizon]
        if rows:
            parts.append(f"<h4>{horizon.capitalize()}</h4>{bullets(rows)}")
    if detail != _FULL:
        parts.append(f'<p class="meta">Outcomes and checkpoints {_SMALL}</p>')
    return "".join(parts) + _more(card.omitted_milestones, "milestone")


def _blocked_task(row: BlockedTask, configured: bool) -> str:
    key = code(row.id)
    if configured:
        key = f'<a href="./planning#{anchor("task", row.id)}">{key}</a>'
    reasons = []
    if row.explicit:
        reasons.append("Marked blocked in its record")
    if row.blockers:
        named = ", ".join(f"{code(id_)} {state(value)}" for id_, value in row.blockers)
        reasons.append(f"Blocked by {named}{', and possibly more' if row.cut else ''}")
    reason = " · ".join(reasons) or "Reason not shown: the records are over the size limits"
    return f"{key} {escape(row.title)} · {state('blocked')} · {reason}"


def _blocked(card: ProjectCard) -> str:
    if not card.blocked:
        if card.errors:
            return "<p>No blocked tasks among the records that loaded.</p>"
        return "<p>No blocked tasks.</p>"
    rows = bullets([_blocked_task(row, card.configured) for row in card.blocked])
    return f"<h4>Blocked tasks</h4>{rows}{_more(card.omitted_blocked, 'blocked task')}"


def _errors(card: ProjectCard) -> str:
    if not card.errors:
        return "<p>No record errors.</p>"
    rows = [
        f"{code(issue.path)}{f' · {escape(issue.field)}' if issue.field else ''}"
        f" · {escape(issue.message)}"
        for issue in card.errors
    ]
    more = _more(card.omitted_errors, "record error")
    return f"<h4>Record errors</h4>{bullets(rows)}{more}"


def _rows(card: ProjectCard, detail: int) -> str:
    if detail != _NAME_ONLY:
        return _milestones(card, detail) + _blocked(card) + _errors(card)
    count = len(card.errors) + card.omitted_errors
    errors = f"<p>{count} record error{'' if count == 1 else 's'}.</p>" if count else ""
    return f'{errors}<p class="meta">Milestones, blocked tasks and error details {_SMALL}</p>'


def _card(card: ProjectCard, detail: int) -> str:
    if card.vision_invalid:
        vision = "The vision could not be read. See the record errors."
    else:
        vision = escape(card.vision) if card.vision else "No vision recorded."
    source = _NO_EVIDENCE
    if card.configured:
        source = (
            '<p class="meta">The configured project. Same snapshot and evidence as its '
            '<a href="./planning">Planning page</a>.</p>'
        )
    return (
        f'<article id="{anchor("project", card.id)}"><h3>{escape(card.id)}</h3>'
        f"<p>{vision}</p>{source}{_rows(card, detail)}</article>"
    )


def _fit(cards: tuple[ProjectCard, ...], budget: int) -> str:
    """Shorten the largest project first, so a big one never pushes a small one out."""
    details = [_FULL] * len(cards)
    parts = [_card(card, _FULL) for card in cards]
    sizes = [len(part.encode()) for part in parts]
    while sum(sizes) > budget and min(details) < _NAME_ONLY:
        index = max(
            (i for i, detail in enumerate(details) if detail < _NAME_ONLY), key=sizes.__getitem__
        )
        details[index] += 1
        parts[index] = _card(cards[index], details[index])
        sizes[index] = len(parts[index].encode())
    return "".join(parts)


def _notices(portfolio: Portfolio) -> str:
    notes = []
    if count := portfolio.unlisted_names:
        noun = "folder or file name is" if count == 1 else "folder or file names are"
        notes.append(f"{count} {noun} not a project identifier, so not listed.")
    if count := portfolio.unscoped_issues:
        noun = "problem is" if count == 1 else "problems are"
        notes.append(
            f"{count} {noun} in shared or misplaced records, which belong to no single project. "
            "Run etat-major workspace validate for the details."
        )
    return "".join(f'<p class="meta">{note}</p>' for note in notes)


def _intro(configured: str) -> str:
    return (
        '<section class="panel"><p>Every project in the workspace, read from the same snapshot '
        f"as Planning. Evidence can be configured for one project only, here {code(configured)}. "
        "In the others, states that need a commit, pull request, check or release read "
        f"{state('unverified')}, which does not mean the work is missing. Acceptance is part of "
        "the task record, so it counts everywhere.</p>"
        '<p class="meta">The configured project is first, then the others by name. The order is '
        "not a ranking, and nothing here compares projects or adds them up. Component files are "
        "not checked on this page.</p>"
    )


def render(view: PlanningView, *, status: SnapshotStatus | None = None) -> str:
    portfolio = view._portfolio
    if portfolio is None:
        raise ValueError("the view was loaded without a portfolio")
    style = _STYLE + _UPDATE_STYLE if status is not None else _STYLE
    head = (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>Portfolio</title><style>{style}</style></head><body><header><h1>Portfolio</h1>"
        '<nav aria-label="Views"><a href="./planning">Planning</a></nav>'
        f"{_update_control(status, './portfolio-refresh', 'Update Portfolio')}</header>"
        f"<main>{_intro(view.project)}{_notices(portfolio)}</section>"
        '<section class="panel"><h2>Projects</h2>'
    )
    tail = f"{_more(portfolio.omitted_projects, 'project')}</section></main></body></html>"
    budget = LIMIT - 1 - len((head + tail).encode())
    return head + _fit(portfolio.projects, budget) + tail
