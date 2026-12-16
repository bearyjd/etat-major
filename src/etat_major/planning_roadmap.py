"""Build a bounded roadmap from the same intent and progress as Planning."""

import json
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from typing import Literal

from etat_major.evidence import ProgressReport, TaskProgress
from etat_major.milestone_proposal import exported_checkpoint, milestone_revision
from etat_major.planning import Checkpoint, Milestone
from etat_major.planning_issues import export_prose, planning_text
from etat_major.record_proposal import exported_acceptance, record_revision
from etat_major.records import Feature
from etat_major.taskfile import Task
from etat_major.workspace import Workspace

MAX_ROWS = 100
MAX_ITEMS = 20
MAX_ID_LENGTH = 128
MAX_BYTES = 256 * 1024


@dataclass(frozen=True)
class CheckpointRow:
    id: str
    title: str
    proof: Literal["commit", "pr", "check", "release", "acceptance"]
    state: Literal["unverified", "proven"] = "unverified"
    proofs: tuple[str, ...] = ()


@dataclass(frozen=True)
class MilestoneRow:
    id: str
    title: str
    horizon: Literal["now", "next", "later"]
    outcome: str
    target_date: str | None
    task_ids: tuple[str, ...]
    feature_ids: tuple[str, ...]
    checkpoints: tuple[CheckpointRow, ...] = ()
    revision: str = ""


@dataclass(frozen=True)
class Blocker:
    id: str
    status: Literal["open", "missing", "unavailable"]


@dataclass(frozen=True)
class TaskDetail:
    id: str
    explicitly_blocked: bool
    blockers: tuple[Blocker, ...]
    acceptance: tuple[str, ...]
    revision: str = ""
    depends_on: tuple[str, ...] = ()


@dataclass(frozen=True)
class AcceptanceItem:
    id: str
    text: str
    state: Literal["unverified"] = "unverified"


@dataclass(frozen=True)
class FeatureDetail:
    id: str
    acceptance: tuple[AcceptanceItem, ...]
    revision: str = ""


@dataclass(frozen=True)
class Roadmap:
    milestones: tuple[MilestoneRow, ...]
    task_details: tuple[TaskDetail, ...]
    feature_details: tuple[FeatureDetail, ...]
    complete: bool
    omitted: dict[str, int]


def _limit[T](items: Sequence[T], cap: int, kind: str, omitted: Counter[str]) -> tuple[T, ...]:
    if len(items) > cap:
        omitted[kind] += len(items) - cap
    return tuple(items[:cap])


def _ids(ids: Iterable[str], cap: int, kind: str, omitted: Counter[str]) -> tuple[str, ...]:
    unique = sorted(set(ids))
    bounded = [id_ for id_ in unique if len(id_) <= MAX_ID_LENGTH]
    if len(unique) > len(bounded):
        omitted[kind] += len(unique) - len(bounded)
    return _limit(bounded, cap, kind, omitted)


def _task_detail(
    key: str, task: Task, states: dict[str, str], ids: set[str], omitted: Counter[str]
) -> TaskDetail:
    dependencies = ()
    if states.get(key) == "blocked":
        dependencies = _ids(
            (
                f"{task.project}/{id_}"
                for id_ in task.depends_on
                if states.get(f"{task.project}/{id_}") != "done"
            ),
            MAX_ITEMS,
            "references",
            omitted,
        )
    blockers = tuple(
        Blocker(id_, "open" if id_ in states else "unavailable" if id_ in ids else "missing")
        for id_ in dependencies
    )
    acceptance = _limit(task.acceptance, MAX_ITEMS, "acceptance_items", omitted)
    return TaskDetail(
        key,
        task.status == "blocked",
        blockers,
        tuple(map(export_prose, acceptance)),
        record_revision(task),
        _ids(
            (f"{task.project}/{id_}" for id_ in task.depends_on),
            MAX_ITEMS,
            "references",
            omitted,
        ),
    )


def _proof_refs(progress: TaskProgress, proof: str) -> tuple[str, ...]:
    """Return the recorded refs that match one checkpoint proof kind."""
    evidence = progress.evidence
    rung = {
        "commit": progress.default_commits,
        "pr": evidence.merged,
        "check": evidence.tested,
        "release": evidence.shipped,
        "acceptance": evidence.accepted,
    }[proof]
    prefix = {"pr": "pr:", "check": "pr:", "commit": "commit:"}.get(proof, "")
    if rung == "unverified":
        return ()
    refs = tuple(ref for ref in rung if ref.startswith(prefix))
    if proof == "check":  # a check proves only a PR that was merged
        merged = {ref for ref in evidence.merged if ref.startswith("pr:")}
        return tuple(ref for ref in refs if ref.partition("/")[0] in merged)
    return refs


def _safe_ref(ref: str) -> str:
    """Escape the one untrusted part of a proof ref: a tag name read from Git."""
    kind, _, name = ref.partition(":")
    if kind != "tag":
        return ref
    return f"tag:{planning_text(name, limit=MAX_ID_LENGTH - len('tag:'))}"


def _checkpoint_row(
    checkpoint: Checkpoint,
    linked: Iterable[TaskProgress],
    omitted: Counter[str],
) -> CheckpointRow:
    """Derive one checkpoint's state from linked tasks' recorded evidence; nothing is stored."""
    id_, title = exported_checkpoint(checkpoint)
    refs = {ref for task in linked for ref in _proof_refs(task, checkpoint.proof)}
    if not refs:
        return CheckpointRow(id_, title, checkpoint.proof)
    safe = {_safe_ref(ref) for ref in refs}
    return CheckpointRow(
        id_,
        title,
        checkpoint.proof,
        "proven",
        _limit(sorted(safe), MAX_ITEMS, "references", omitted),
    )


def build_roadmap(ws: Workspace, project: str, report: ProgressReport) -> Roadmap:
    omitted: Counter[str] = Counter()
    milestones = {m.id: m for p, m in ws.milestones if p == project}
    tasks = {f"{project}/{t.id}": t for t in ws.tasks if t.project == project}
    features = {f"{project}/{f.id}": f for f in ws.features if f.project == project}
    task_members: defaultdict[str, list[str]] = defaultdict(list)
    progress = {row.key: row for row in report.tasks}
    steps: defaultdict[tuple[str, str], list[TaskProgress]] = defaultdict(list)
    feature_members: defaultdict[str, list[str]] = defaultdict(list)
    for key, task in tasks.items():
        if task.milestone is not None:
            task_members[task.milestone].append(key)
            if task.checkpoint is not None and key in progress:
                steps[(task.milestone, task.checkpoint)].append(progress[key])
    for key, feature in features.items():
        for ref in feature.milestones:
            if ref.project == project:
                feature_members[ref.id].append(key)
    scoped_milestones = {f"{project}/{id_}": row for id_, row in milestones.items()}
    milestone_ids = _ids(scoped_milestones, MAX_ROWS, "milestones", omitted)
    rows = tuple(
        _milestone_row(key, scoped_milestones[key], task_members, feature_members, steps, omitted)
        for key in milestone_ids
    )
    states = {row.key: row.state for row in report.tasks if row.key in tasks}
    task_keys = _ids(tasks, MAX_ROWS, "task_details", omitted)
    available = set(tasks)
    task_rows = tuple(
        _task_detail(key, tasks[key], states, available, omitted) for key in task_keys
    )
    feature_keys = _ids(features, MAX_ROWS, "feature_details", omitted)
    feature_rows = tuple(_feature_detail(key, features[key], omitted) for key in feature_keys)
    valid = not (ws.omitted_issues or any(issue.blocking for issue in ws.issues))
    valid = (
        valid
        and task_members.keys() <= milestones.keys()
        and feature_members.keys() <= milestones.keys()
    )
    result = Roadmap(rows, task_rows, feature_rows, valid and not omitted, dict(omitted))
    if len(json.dumps(asdict(result), indent=2)) <= MAX_BYTES:
        return result
    return Roadmap(
        (),
        (),
        (),
        False,
        {
            **omitted,
            "milestones": len(milestones),
            "task_details": len(tasks),
            "feature_details": len(features),
        },
    )


def _milestone_row(
    key: str,
    milestone: Milestone,
    tasks: defaultdict[str, list[str]],
    features: defaultdict[str, list[str]],
    steps: Mapping[tuple[str, str], list[TaskProgress]],
    omitted: Counter[str],
) -> MilestoneRow:
    return MilestoneRow(
        key,
        planning_text(milestone.title, limit=256),
        milestone.horizon,
        export_prose(milestone.outcome),
        milestone.target_date.isoformat() if milestone.target_date else None,
        _ids(tasks.get(milestone.id, ()), MAX_ITEMS, "references", omitted),
        _ids(features.get(milestone.id, ()), MAX_ITEMS, "references", omitted),
        tuple(
            _checkpoint_row(c, steps.get((milestone.id, c.id), ()), omitted)
            for c in milestone.checkpoints
        ),
        milestone_revision(milestone),
    )


def _feature_detail(key: str, feature: Feature, omitted: Counter[str]) -> FeatureDetail:
    items = _limit(feature.acceptance, MAX_ITEMS, "acceptance_items", omitted)
    return FeatureDetail(
        key,
        tuple(AcceptanceItem(*exported_acceptance(item)) for item in items),
        record_revision(feature),
    )
