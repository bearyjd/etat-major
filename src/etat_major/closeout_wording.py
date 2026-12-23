"""Turn a person's new wording for a milestone into one patch, through the propose code.

A file is an ordinary milestone or record proposal that may change text only: a milestone's
outcome and checkpoint titles, and the text of existing acceptance items. The propose code
refuses a stale record, a done task and an accepted feature. Nothing is written.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from pathlib import Path

from etat_major.milestone_proposal import SCHEMA as MILESTONE_SCHEMA
from etat_major.milestone_proposal import (
    StaleMilestone,
    exported_checkpoint,
    milestone_patch,
    milestone_revision,
    read_json,
)
from etat_major.planning import Milestone
from etat_major.record_proposal import SCHEMA as RECORD_SCHEMA
from etat_major.record_proposal import _export_gap, _repeats, record_patch, record_revision
from etat_major.records import Feature
from etat_major.refs import Ref
from etat_major.roadmap_preview import _validate_values
from etat_major.taskfile import Task, TaskFileError
from etat_major.workspace import Workspace

_WORDING = {"milestone": ("outcome", "checkpoints"), "record": ("acceptance",)}
_STALE = "stale: the record changed while it was read; run the comparison again"


def _members(ws: Workspace, project: str, id_: str) -> Iterator[Feature | Task]:
    target = Ref("milestone", id_, project=project)
    yield from (r for r in ws.features if r.project == project and target in r.milestones)
    yield from (r for r in ws.tasks if (r.project, r.milestone) == (project, id_))


def _refuse(path: Path, field: str, message: str) -> None:
    raise TaskFileError(path, field, message)


def _check_fields(path: Path, data: dict, kind: str) -> None:
    changes = data.get("set")
    if not isinstance(changes, dict):
        _refuse(path, "set", "expected at least one field to change")
    for name in sorted(changes.keys() - set(_WORDING[kind])):
        _refuse(path, f"set.{name}", "a closeout changes wording only")


def _milestone_patch(
    path: Path, data: dict, workspace: Path, project: str, now: Milestone
) -> tuple[str, str]:
    _check_fields(path, data, "milestone")
    if data.get("milestone") != now.id:
        _refuse(path, "milestone", "expected the milestone being closed out")
    patch = milestone_patch(path, workspace, project, content=data)
    if milestone_revision(now) != data["base"]:
        raise StaleMilestone(path, "base", _STALE)
    steps = data["set"].get("checkpoints")
    kept = [(step.id, step.proof) for step in now.checkpoints]
    if steps is not None and [(step["id"], step["proof"]) for step in steps] != kept:
        _refuse(path, "set.checkpoints", "a closeout keeps every checkpoint, its id and its proof")
    return f"milestone:{now.id}", patch


def _moves(old: Sequence[str], new: Sequence[str]) -> bool:
    """Whether an existing item, which has no id, stands at another place in the new list."""
    before, after = ([" ".join(item.split()) for item in items] for items in (old, new))
    known = set(before)
    return any(was != now and now in known for was, now in zip(before, after, strict=True))


def _record_patch(
    path: Path, data: dict, workspace: Path, project: str, members: list[Feature | Task]
) -> tuple[str, str]:
    _check_fields(path, data, "record")
    model = {"feature": Feature, "task": Task}.get(str(data.get("kind")))
    now = next((r for r in members if type(r) is model and r.id == data.get("record")), None)
    if now is None:
        _refuse(path, "record", "expected a feature or task of the milestone being closed out")
    patch = record_patch(path, workspace, project, content=data)
    if record_revision(now) != data["base"]:
        raise StaleMilestone(path, "base", _STALE)
    items = data["set"]["acceptance"]
    if isinstance(now, Feature):
        same = [item["id"] for item in items] == [item.id for item in now.acceptance]
    else:
        same = len(items) == len(now.acceptance) and not _moves(now.acceptance, items)
    if not same:
        _refuse(path, "set.acceptance", "a closeout keeps every acceptance item, in order")
    return f"{data['kind']}:{now.id}", patch


def wording_patch(
    paths: list[Path], workspace: Path, ws: Workspace, project: str, milestone: Milestone
) -> str:
    """Return one patch for every file, or raise when any file is refused."""
    members = list(_members(ws, project, milestone.id))
    patches: dict[str, str] = {}
    for path in paths:
        data = read_json(path)
        schema = data.get("schema") if isinstance(data, dict) else None
        if schema == MILESTONE_SCHEMA:
            key, patch = _milestone_patch(path, data, workspace, project, milestone)
        elif schema == RECORD_SCHEMA:
            key, patch = _record_patch(path, data, workspace, project, members)
        else:
            _refuse(path, "schema", f"expected {MILESTONE_SCHEMA} or {RECORD_SCHEMA}")
        if key in patches:
            _refuse(path, "record", "two files change the same record")
        patches[key] = patch
    return "".join(patches.values())


def _usable(field: str, value: object) -> bool:
    try:
        _validate_values(Path("closeout"), f"set.{field}", value)
    except TaskFileError:
        return False
    return bool(value)


def starting_proposals(ws: Workspace, project: str, now: Milestone) -> list[dict[str, object]]:
    """Return proposals that hold the wording now, for a person to edit and send back.

    A record or field that the propose code would refuse is left out.
    """
    steps = [step.model_dump() for step in now.checkpoints]
    wording = {"outcome": now.outcome, "checkpoints": steps}
    if any(exported_checkpoint(step) != (step.id, step.title) for step in now.checkpoints):
        del wording["checkpoints"]
    changes = {name: value for name, value in wording.items() if _usable(name, value)}
    base = milestone_revision(now)
    head = {"schema": MILESTONE_SCHEMA, "milestone": now.id, "base": base}
    rows: list[dict[str, object]] = [{**head, "set": changes}] if changes else []
    for record in _members(ws, project, now.id):
        feature = isinstance(record, Feature)
        if record.accepted_by is not None or _export_gap(record, "acceptance"):
            continue
        items = [item.model_dump() if feature else item for item in record.acceptance]
        if _usable("acceptance", items) and not _repeats(items):
            kind = "feature" if feature else "task"
            head = {"schema": RECORD_SCHEMA, "kind": kind, "record": record.id}
            rows.append({**head, "base": record_revision(record), "set": {"acceptance": items}})
    return rows
