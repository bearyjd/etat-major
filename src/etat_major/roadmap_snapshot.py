"""Export chosen milestones of one project to a single HTML file that a person can share.

Records nobody picked are dropped before the page is built, so the renderer never holds them.
States are derived from the whole project first, exactly as Planning derives them.
"""

from __future__ import annotations

import re
import sys
from collections import Counter
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path

from etat_major.components import MAX_PROJECT_ID_LENGTH
from etat_major.discover_html import LIMIT
from etat_major.evidence import ArchitectureIndexes, ProgressReport, derive_progress
from etat_major.evidence_git import EMPTY_GIT_EVIDENCE, load_git
from etat_major.evidence_records import load_prs, load_releases
from etat_major.localfiles import write_new_text
from etat_major.planning_issues import RefreshIssueLog, planning_text, project_issue_filter
from etat_major.planning_roadmap import (
    MAX_ID_LENGTH,
    MAX_ROWS,
    CheckpointRow,
    MilestoneRow,
    build_roadmap,
)
from etat_major.record_state import UNKNOWN, RecordState, load_record_state
from etat_major.refs import PROJECT_ID
from etat_major.roadmap_snapshot_html import render
from etat_major.taskfile import TaskFileError
from etat_major.workspace import Workspace, load_workspace

_COMMAND = Path("export snapshot")


@dataclass(frozen=True)
class SnapshotInputs:
    workspace: Path
    project: str
    milestones: tuple[str, ...]
    repo: Path | None = None
    prs: Path | None = None
    releases: Path | None = None


@dataclass(frozen=True)
class SnapshotItem:
    id: str
    title: str
    state: str


@dataclass(frozen=True)
class SnapshotMilestone:
    id: str
    title: str
    horizon: str
    outcome: str
    target_date: str | None
    checkpoints: tuple[CheckpointRow, ...]
    features: tuple[SnapshotItem, ...]
    tasks: tuple[SnapshotItem, ...]
    omitted_features: int
    omitted_tasks: int


@dataclass(frozen=True)
class Snapshot:
    project: str
    milestones: tuple[SnapshotMilestone, ...]
    state: RecordState
    exported_on: str
    evidence: tuple[str, ...]  # fixed names of the evidence inputs that were read
    incomplete: bool


def _error(field: str, message: str) -> TaskFileError:
    return TaskFileError(_COMMAND, field, message)


def _check_arguments(inputs: SnapshotInputs) -> None:
    project = inputs.project
    if len(project) > MAX_PROJECT_ID_LENGTH or not re.fullmatch(PROJECT_ID, project):
        raise _error("project", "expected a project identifier")
    if not inputs.milestones:
        raise _error("milestone", "choose at least one milestone")
    for id_ in inputs.milestones:
        if len(id_) > MAX_ID_LENGTH or not re.fullmatch(r"[a-z0-9]+", id_):
            raise _error("milestone", "expected a milestone id such as m3")
    if len(set(inputs.milestones)) > MAX_ROWS:
        raise _error("milestone", f"choose at most {MAX_ROWS} milestones")


def _only_chosen(ws: Workspace, project: str, chosen: frozenset[str]) -> Workspace:
    """Keep the chosen milestones and the records shown under them, and nothing else."""
    milestones = {m.id: (p, m) for p, m in ws.milestones if p == project and m.id in chosen}
    for id_ in sorted(chosen - milestones.keys()):
        raise _error("milestone", f"no valid milestone {id_} in this project")
    tasks = {t.id: t for t in ws.tasks if t.project == project}
    return Workspace(
        research=(),
        decisions=(),
        features=tuple(
            f
            for f in ws.features
            if any(ref.project == project and ref.id in chosen for ref in f.milestones)
        ),
        issues=(),
        tasks=tuple(t for t in tasks.values() if t.milestone in chosen),
        milestones=tuple(milestones.values()),
    )


def _load_report(inputs: SnapshotInputs, ws: Workspace) -> ProgressReport:
    prs = load_prs(inputs.prs) if inputs.prs is not None else ()
    releases = load_releases(inputs.releases) if inputs.releases is not None else ()
    git = EMPTY_GIT_EVIDENCE
    if inputs.repo is not None:
        known = frozenset(f"{task.project}/{task.id}" for task in ws.tasks)
        git = load_git(inputs.repo, prs, releases, known)
    return derive_progress(ws, git, prs, (), None, ArchitectureIndexes())


def _milestone(
    row: MilestoneRow, items: dict[str, dict[str, SnapshotItem]], members: Counter[tuple[str, str]]
) -> SnapshotMilestone:
    return SnapshotMilestone(
        row.id,
        row.title,
        row.horizon,
        row.outcome,
        row.target_date,
        tuple(replace(step, proofs=()) for step in row.checkpoints),
        tuple(items["feature"][key] for key in row.feature_ids),
        tuple(items["task"][key] for key in row.task_ids),
        members["feature", row.id] - len(row.feature_ids),
        members["task", row.id] - len(row.task_ids),
    )


def _rows(ws: Workspace, project: str, report: ProgressReport) -> tuple[SnapshotMilestone, ...]:
    """Build the chosen rows with Planning's own roadmap, states and size caps."""
    roadmap = build_roadmap(ws, project, report)
    if len(roadmap.milestones) != len(ws.milestones):
        raise _error("milestone", "the roadmap size limit is exceeded; choose fewer milestones")
    states = {
        "feature": {row.key: row.state for row in report.features},
        "task": {row.key: row.state for row in report.tasks},
    }
    items = {
        kind: {
            key: SnapshotItem(key, planning_text(record.title), states[kind][key])
            for record in records
            for key in (f"{project}/{record.id}",)
        }
        for kind, records in (("feature", ws.features), ("task", ws.tasks))
    }
    members = Counter(("task", f"{project}/{task.milestone}") for task in ws.tasks)
    for feature in ws.features:
        members.update({("feature", f"{project}/{ref.id}") for ref in feature.milestones})
    return tuple(_milestone(row, items, members) for row in roadmap.milestones)


def _scoped(inputs: SnapshotInputs) -> tuple[Workspace, bool]:
    """Load the project's intent as Planning does, and say whether records had problems."""
    shared: Counter[str] = Counter()
    accept = project_issue_filter(inputs.project, shared, RefreshIssueLog())
    ws = load_workspace(inputs.workspace, issue_filter=accept)
    features = {}
    for feature in ws.features:
        if feature.project == inputs.project:
            features.setdefault(feature.id, feature)
    problems = bool(ws.issues or ws.omitted_issues or shared)
    return replace(ws, features=tuple(features.values())), problems


def build_snapshot(inputs: SnapshotInputs) -> Snapshot:
    _check_arguments(inputs)
    before = load_record_state(inputs.workspace)
    ws, problems = _scoped(inputs)
    chosen = _only_chosen(ws, inputs.project, frozenset(inputs.milestones))
    rows = _rows(chosen, inputs.project, _load_report(inputs, ws))
    state = before if load_record_state(inputs.workspace) == before else UNKNOWN
    supplied = (
        ("local Git", inputs.repo),
        ("pull requests", inputs.prs),
        ("releases", inputs.releases),
    )
    return Snapshot(
        inputs.project,
        rows,
        state,
        datetime.now(UTC).date().isoformat(),
        tuple(name for name, path in supplied if path is not None),
        problems,
    )


def write_snapshot(inputs: SnapshotInputs, out: Path | None) -> bool:
    """Write the page to stdout or to one new file. Return whether it may be incomplete."""
    snapshot = build_snapshot(inputs)
    html = render(snapshot)
    if len(html.encode()) > LIMIT:
        limit = f"{LIMIT // 1024} KiB"
        raise _error("milestone", f"the file would exceed {limit}; choose fewer milestones")
    if out is None:
        sys.stdout.flush()
        sys.stdout.buffer.write(html.encode())  # the page declares UTF-8, whatever the locale
        sys.stdout.buffer.flush()
        return snapshot.incomplete
    try:
        write_new_text(out, html)
    except FileExistsError:
        raise _error("out", "the output file already exists") from None
    except (OSError, ValueError) as exc:
        detail = exc.strerror if isinstance(exc, OSError) else "expected a new file name"
        raise _error("out", detail or "cannot create the output file") from None
    return snapshot.incomplete
