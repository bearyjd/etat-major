"""Render checkpoint states, and list milestones without checkpoints and unlinked checkpoints.

A checkpoint's state comes only from tasks that name it, so an unlinked one has no evidence
to look at. That list reports missing links. It is not a state, and nothing here is stored.
"""

from __future__ import annotations

from dataclasses import dataclass
from html import escape
from typing import TYPE_CHECKING

from etat_major.milestone_proposal import exported_checkpoint
from etat_major.planning_issues import planning_text
from etat_major.planning_markup import bullets, code, state
from etat_major.planning_roadmap import MAX_ROWS

if TYPE_CHECKING:
    from etat_major.planning_roadmap import CheckpointRow, Roadmap
    from etat_major.workspace import Workspace

# What planning_roadmap._proof_refs reads for each proof kind.
_NEEDS = {
    "commit": "a linked task's commit on the default branch",
    "pr": "a linked task's merged pull request",
    "check": "passing recorded checks on a linked task's merged pull request",
    "release": "a release tag that contains a linked task's merged pull request",
    "acceptance": "a person's acceptance recorded on a linked task that is done",
}
_NOTE = (
    '<p class="meta">Checkpoint evidence is read only from tasks that name the checkpoint. '
    "Being listed here does not mean the work is missing or failed. A milestone without "
    "checkpoints names no proof, and a checkpoint that no task record links to has no recorded "
    "evidence that could count for it yet. A link is not proof, so a checkpoint that is not "
    "listed may still be unverified. Derived from the records, never stored.</p>"
)
_PROBLEMS = (
    '<p class="meta">Some task or milestone records have problems, so a link may be missing '
    "from this page. See Sources.</p>"
)


_CLOSEOUT = (
    '<p class="meta">Every checkpoint is proven. Closeout is not recorded: no record says '
    "whether the approved wording was compared with the result. Skipping it is allowed and "
    "blocks nothing. To compare, run <code>etat-major milestone closeout</code>.</p>"
)


def _closeout_note(rows: tuple[CheckpointRow, ...]) -> str:
    return _CLOSEOUT if all(row.state == "proven" for row in rows) else ""


def checkpoint_item(row: CheckpointRow) -> str:
    """Render one checkpoint's proof kind and derived state."""
    proofs = ", ".join(map(code, row.proofs))
    note = f" via {proofs}" if proofs else " (no recorded proof)"
    return f"{escape(row.title)} · {escape(row.proof)} · {state(row.state)}{note}"


def milestones_section(roadmap: Roadmap | None) -> str:
    """Render the derived state of every checkpoint, by milestone."""
    body = "".join(
        f"<h3>{escape(row.title)}</h3>{bullets([checkpoint_item(c) for c in row.checkpoints])}"
        f"{_closeout_note(row.checkpoints)}"
        for row in (roadmap.milestones if roadmap is not None else ())
        if row.checkpoints
    )
    if not body:
        return ""
    note = '<p class="meta">Derived from recorded evidence of linked tasks; never stored.</p>'
    return f'<section id="milestones"><h2>Checkpoints</h2>{note}{body}</section>'


@dataclass(frozen=True)
class UnlinkedCheckpoint:
    milestone: str
    milestone_title: str
    id: str
    title: str
    proof: str


@dataclass(frozen=True)
class CheckpointLinks:
    bare_milestones: tuple[tuple[str, str], ...]  # (key, title)
    unlinked: tuple[UnlinkedCheckpoint, ...]
    record_problems: bool = False


def checkpoint_links(ws: Workspace, project: str) -> CheckpointLinks:
    """Compare one project's milestones with the checkpoint links in its task records."""
    linked = {(t.milestone, t.checkpoint) for t in ws.tasks if t.project == project}
    milestones = {m.id: m for p, m in ws.milestones if p == project}
    bare, unlinked = [], []
    for id_, milestone in sorted(milestones.items()):
        key, title = f"{project}/{id_}", planning_text(milestone.title, limit=256)
        if not milestone.checkpoints:
            bare.append((key, title))
        unlinked += [
            UnlinkedCheckpoint(key, title, *exported_checkpoint(step), step.proof)
            for step in milestone.checkpoints
            if (id_, step.id) not in linked
        ]
    records = ("tasks", "milestones", "task:", "milestone:")
    problems = bool(ws.omitted_issues) or any(i.path.startswith(records) for i in ws.issues)
    return CheckpointLinks(tuple(bare), tuple(unlinked), problems)


def _group(title: str, items: list[str], noun: str) -> str:
    if not items:
        return ""
    hidden = len(items) - MAX_ROWS
    more = f"{hidden} more {noun}{'' if hidden == 1 else 's'} not shown"
    cut = f'<p class="meta">{more}</p>' if hidden > 0 else ""
    return f"<h3>{title}</h3>{bullets(items[:MAX_ROWS])}{cut}"


def checkpoint_links_section(links: CheckpointLinks | None) -> str:
    """Render the list, or nothing when there is no missing link to report."""
    if links is None or not (links.bare_milestones or links.unlinked):
        return ""
    bare = [f"{escape(title)} · {code(key)}" for key, title in links.bare_milestones]
    unlinked = [
        f"{escape(row.title)} · {code(row.id)} in {escape(row.milestone_title)} "
        f"{code(row.milestone)} · Needs {_NEEDS[row.proof]}"
        for row in links.unlinked
    ]
    return (
        f'<section id="checkpoint-links"><h2>Missing checkpoint links</h2>{_NOTE}'
        f"{_PROBLEMS if links.record_problems else ''}"
        f"{_group('Milestones without checkpoints', bare, 'milestone')}"
        f"{_group('Checkpoints no task links to', unlinked, 'checkpoint')}</section>"
    )
