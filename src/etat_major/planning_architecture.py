"""Project a feature's traced architecture links into Planning rows and page markup.

States come from ``trace``; nothing here decides whether a target exists.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from html import escape
from typing import TYPE_CHECKING

from etat_major.planning_issues import planning_text

if TYPE_CHECKING:
    from etat_major.records import Feature
    from etat_major.refs import Ref
    from etat_major.trace import ArchLine

MAX_LINKS = 20
ARCHITECTURE_NOTE = (
    '<p class="meta" id="architecture-states">Architecture states compare intent with the '
    "supplied recordings. They are not progress: progress comes only from task evidence. "
    "Built: a new target is in the recording. Gap: a new target is not. Existing: the target "
    "is recorded or declared. Stale: a target expected to exist was not found. Unverified: no "
    "usable recording or component model was supplied for it.</p>"
)
_GROUPS = (
    ("Planned (new)", frozenset({"new"})),
    ("Existing code (modifies, uses)", frozenset({"modifies", "uses"})),
)


@dataclass(frozen=True)
class ArchRow:
    ref: str
    relation: str
    state: str
    provenance: str
    target: str | None


def _public_ref(ref: Ref) -> str:
    if ref.kind == "component":
        return str(ref)
    label = f"{ref.kind}:{planning_text(ref.id)}"
    return label if ref.fragment is None else f"{label}#{planning_text(ref.fragment)}"


def architecture_rows(lines: Iterable[ArchLine], project: str) -> tuple[ArchRow, ...]:
    """Return the links of one project; links to other projects are left out."""
    return tuple(
        ArchRow(
            _public_ref(line.ref),
            line.relation,
            line.state,
            line.provenance,
            f"{project}/{line.ref.id}"
            if line.ref.kind == "component" and line.state == "existing"
            else None,
        )
        for line in lines
        if line.ref.project in (None, project)
    )


def outside_link_counts(features: Iterable[Feature]) -> dict[str, int]:
    """Count the links ``architecture_rows`` leaves out, by feature key."""
    return {
        f"{feature.project}/{feature.id}": sum(
            link.ref.project not in (None, feature.project) for link in feature.architecture
        )
        for feature in features
    }


def _omitted(rows: tuple[ArchRow, ...], outside: int) -> str:
    notes = []
    if hidden := rows[MAX_LINKS:]:
        states = ", ".join(
            f"{count} {escape(state)}"
            for state, count in sorted(Counter(row.state for row in hidden).items())
        )
        noun = "link" if len(hidden) == 1 else "links"
        notes.append(f"{len(hidden)} more {noun} not shown: {states}")
    if outside:
        noun = "link to another project" if outside == 1 else "links to other projects"
        notes.append(f"{outside} {noun} not shown")
    return "".join(f'<p class="meta">{note}</p>' for note in notes)


def architecture_section(
    rows: tuple[ArchRow, ...], outside: int, render_row: Callable[[ArchRow], str]
) -> str:
    """Render at most ``MAX_LINKS`` links, planned targets before existing code."""
    if not rows and not outside:
        return ""
    shown = rows[:MAX_LINKS]
    groups = []
    for title, relations in _GROUPS:
        items = "".join(
            f'<li data-relation="{escape(row.relation)}">{render_row(row)}</li>'
            for row in shown
            if row.relation in relations
        )
        if items:
            groups.append(f'<p class="meta">{title}</p><ul>{items}</ul>')
    return f"<h4>Architecture</h4>{''.join(groups)}{_omitted(rows, outside)}"
