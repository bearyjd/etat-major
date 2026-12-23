"""Render a roadmap snapshot as one HTML file with no script, link or outside resource."""

from __future__ import annotations

from html import escape
from typing import TYPE_CHECKING

from etat_major.planning_markup import bullets, code, state

if TYPE_CHECKING:
    from etat_major.planning_roadmap import CheckpointRow
    from etat_major.roadmap_snapshot import Snapshot, SnapshotItem, SnapshotMilestone

_POLICY = "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"
_STYLE = """
* { box-sizing: border-box; }
html { color-scheme: light; }
body {
    margin: 0 auto; max-width: 60rem; padding: 1.5rem 1rem 3rem; background: #f5f2eb;
    color: #202a2b; font: 1rem/1.55 system-ui, sans-serif; overflow-wrap: anywhere;
}
h1, h2 { font-family: Georgia, serif; font-weight: normal; line-height: 1.15; }
h1 { margin: 0 0 1rem; font-size: 2rem; }
h2 { margin: 1.75rem 0 .75rem; font-size: 1.6rem; }
h3 { margin: 0 0 .3rem; font-size: 1.15rem; }
h4 { margin: .9rem 0 .3rem; font-size: 1rem; }
p { margin: 0 0 .55rem; }
article, dl {
    background: #fffdf8; border: 1px solid #d3d5ca; border-radius: .35rem;
    padding: 1rem; margin: 0 0 .75rem;
}
dl { display: grid; grid-template-columns: minmax(0, 9rem) minmax(0, 1fr); gap: .3rem .8rem; }
dt { color: #4a5551; }
dd { margin: 0; }
ul { margin: 0; padding-inline-start: 1.25rem; }
li + li { margin-top: .3rem; }
.meta { color: #4a5551; font-size: .85rem; }
.text { white-space: pre-line; }
.state {
    display: inline-block; background: #e7ede5; color: #304642;
    padding: .1rem .45rem; border-radius: .2rem; font-size: .8rem;
}
code { font-family: ui-monospace, monospace; font-size: .86em; }
"""
_PROOFS = {
    "commit": "a commit on the default branch",
    "pr": "a merged pull request",
    "check": "passing checks on a merged pull request",
    "release": "a release",
    "acceptance": "a person's acceptance",
}
_UNVERIFIED = "unverified"


def _facts(snapshot: Snapshot) -> str:
    source = snapshot.state
    changed = {True: "yes", False: "no", None: _UNVERIFIED}[source.changed]
    rows = (
        ("Exported on", f"{escape(snapshot.exported_on)} (UTC)"),
        ("Source revision", code(source.revision) if source.revision else _UNVERIFIED),
        ("Revision date", f"{escape(source.date)} (UTC)" if source.date else _UNVERIFIED),
        ("Uncommitted changes", changed),
        ("Evidence read", escape(", ".join(snapshot.evidence)) or "task and feature records only"),
    )
    return "<dl>" + "".join(f"<dt>{name}</dt><dd>{value}</dd>" for name, value in rows) + "</dl>"


def _notes(snapshot: Snapshot) -> str:
    notes = [
        "This is a copy made on the export date. It does not update, so compare the revision "
        "before relying on it. It holds only the milestones chosen for it, with the features and "
        "tasks under them.",
        "States are derived from recorded evidence. Unverified means that no recorded proof was "
        "read, not that the work is missing. Done means that a person accepted the task.",
    ]
    if snapshot.state.changed:
        notes.append(
            "The workspace records had changes that were not committed, so this page may not "
            "match the revision above."
        )
    if snapshot.incomplete:
        notes.append("Some records had problems when this was made, so it may be incomplete.")
    return "".join(f'<p class="meta">{note}</p>' for note in notes)


def _checkpoint(row: CheckpointRow) -> str:
    proof = f'<span class="meta">needs {_PROOFS[row.proof]}</span>'
    return f"{escape(row.title)} {proof} {state(row.state)}"


def _items(title: str, noun: str, rows: tuple[SnapshotItem, ...], omitted: int) -> str:
    if not rows and not omitted:
        return ""
    lines = [f"{escape(row.title)} {code(row.id)} {state(row.state)}" for row in rows]
    plural = "" if omitted == 1 else "s"
    more = f'<p class="meta">{omitted} more {noun}{plural} not shown</p>' if omitted else ""
    return f"<h4>{title}</h4>{bullets(lines)}{more}"


def _milestone(row: SnapshotMilestone) -> str:
    due = f" · Target {escape(row.target_date)}" if row.target_date else ""
    steps = '<p class="meta">No checkpoints, so no proof is named.</p>'
    if row.checkpoints:
        steps = f"<h4>Checkpoints</h4>{bullets(list(map(_checkpoint, row.checkpoints)))}"
    return (
        f'<article><h3>{escape(row.title)}</h3><p class="meta">{code(row.id)}{due}</p>'
        f'<p class="text">{escape(row.outcome)}</p>{steps}'
        f"{_items('Features', 'feature', row.features, row.omitted_features)}"
        f"{_items('Tasks', 'task', row.tasks, row.omitted_tasks)}</article>"
    )


def render(snapshot: Snapshot) -> str:
    title = f"Roadmap snapshot: {escape(snapshot.project)}"
    groups = []
    for horizon in ("now", "next", "later"):
        rows = [_milestone(row) for row in snapshot.milestones if row.horizon == horizon]
        if rows:
            groups.append(f"<section><h2>{horizon.capitalize()}</h2>{''.join(rows)}</section>")
    html = (
        '<!doctype html>\n<html lang="en"><head><meta charset="utf-8">'
        f'<meta http-equiv="Content-Security-Policy" content="{escape(_POLICY)}">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{title}</title><style>{_STYLE}</style></head><body><main><h1>{title}</h1>"
        f"{_facts(snapshot)}{_notes(snapshot)}{''.join(groups)}</main></body></html>\n"
    )
    # ASCII with character references, so no terminal or editor encoding can garble a copy.
    return html.encode("ascii", "xmlcharrefreplace").decode("ascii")
