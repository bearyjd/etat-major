"""Turn a local Spec Kit or OpenSpec folder into a patch of proposed records.

Features are written as `proposed` and tasks as `draft`, whatever the source says. The
command writes nothing. What it does not carry over is returned as a list to print.
"""

import re
from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from etat_major import plan_openspec, plan_spec_kit
from etat_major.localfiles import open_directory
from etat_major.plan_fields import DraftTask, Notes, ProposedFeature
from etat_major.plan_source import PlanFolder
from etat_major.proposal_input import new_file_patch, text_value
from etat_major.records import Feature
from etat_major.refs import PROJECT_ID
from etat_major.research_brief import _contains_sensitive
from etat_major.roadmap_preview import _MAX_RECORDS, _existing_ids
from etat_major.taskfile import Task, TaskFileError
from etat_major.text_safety import safe
from etat_major.yaml_text import dump_readable

FORMATS = {"spec-kit": plan_spec_kit, "openspec": plan_openspec}
_LABELS = {"spec-kit": "Spec Kit", "openspec": "OpenSpec"}
MAX_TASKS = 200


@dataclass(frozen=True)
class PlanOptions:
    project: str
    source_format: str | None = None
    only: tuple[str, ...] = ()
    owner: str | None = None
    initiative: str | None = None


def _check_options(path: Path, options: PlanOptions) -> None:
    if (
        options.project == "drafts"
        or len(options.project) > 128
        or not re.fullmatch(PROJECT_ID, options.project)
        or _contains_sensitive(options.project)
    ):
        raise TaskFileError(path, "project", "expected a safe project identifier")
    if (options.owner is None) != (options.initiative is None):
        raise TaskFileError(path, "owner", "--owner and --initiative go together")
    if options.owner is not None:
        text_value(path, "owner", options.owner)
        text_value(path, "initiative", options.initiative)


def _format(plan: PlanFolder, wanted: str | None) -> str:
    entries = plan.entries(".")
    found = [name for name, module in FORMATS.items() if module.ROOT in entries]
    if wanted is not None:
        if wanted not in found:
            raise TaskFileError(plan.path, "plan", f"no {FORMATS[wanted].ROOT} folder here")
        return wanted
    if not found:
        raise TaskFileError(
            plan.path, "plan", "expected the project folder that holds specs or openspec"
        )
    if len(found) > 1:
        raise TaskFileError(plan.path, "plan", "both formats are here; choose one with --from")
    return found[0]


def _selected(plan: PlanFolder, root: str, names: list[str], only: tuple, notes: Notes) -> list:
    unknown = sorted(set(only) - set(names))
    if unknown:
        shown = safe(unknown[0], limit=128)
        raise TaskFileError(plan.path, "only", f"no feature or change folder named {shown}")
    chosen = [name for name in names if not only or name in only]
    for name in names:
        if name not in chosen:
            notes.add(f"{root}/{name}", "not selected by --only")
    if len(chosen) > _MAX_RECORDS:
        raise TaskFileError(
            plan.path, "plan", f"more than {_MAX_RECORDS} folders; choose some with --only"
        )
    return chosen


def _read(plan: PlanFolder, source_format: str, options: PlanOptions, notes: Notes):
    module = FORMATS[source_format]
    root = "openspec/changes" if source_format == "openspec" else module.ROOT
    names = module.folders(plan, notes)
    chosen = _selected(plan, root, names, options.only, notes)
    context = len(notes.lines)
    found = [module.read_feature(plan, name, notes) for name in chosen]
    features = [feature for feature in found if feature is not None]
    if not features:
        why = f": {notes.lines[context]}" if len(notes.lines) > context else ""
        raise TaskFileError(plan.path, "plan", f"nothing to import{why}")
    return features


def _next_ids(workspace: Path, section: str, project: str, path: Path, count: int) -> list[str]:
    """Return free four-digit ids after the highest one in the project's folder."""
    used = _existing_ids(workspace, section, project, path, count)
    numbers = [int(i) for i in used if re.fullmatch(r"[0-9]{1,9}", i)]
    start = max(numbers, default=0) + 1
    return [f"{number:04d}" for number in range(start, start + count)]


def _record(target: str, record: Feature | Task, fields: dict, body: list[str]) -> str:
    text = "".join(f"{line}\n" for line in body)
    return new_file_patch(target, f"---\n{dump_readable(fields)}---\n\n{text}")


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60].strip("-") or "plan"


def _task_patch(task: DraftTask, task_id: str, name: str, label: str, options: PlanOptions) -> str:
    fields = {
        "id": task_id,
        "title": task.title,
        "initiative": options.initiative,
        "project": options.project,
        "owner": options.owner,
        "status": "draft",
        "acceptance": list(task.items),
    }
    first, last = task.lines
    body = [
        f"Imported from {label}. Nobody has reviewed it.",
        "",
        f"- Source: `{task.source}`, items on lines {first} to {last}",
        f"- The source ticks {task.ticked} of {len(task.items)} items. A tick is not evidence.",
    ]
    target = f"tasks/{options.project}/{task_id}-{_slug(name)}.md"
    return _record(target, Task.model_validate(fields), fields, body)


def _feature_patch(
    feature: ProposedFeature, feature_id: str, task_ids: list[str], label: str, project: str
) -> str:
    fields = {
        "id": feature_id,
        "project": project,
        "title": feature.title,
        "status": "proposed",
        "problem": feature.problem,
        "outcome": feature.outcome,
        "tasks": [f"task:{project}/{task_id}" for task_id in task_ids],
        "acceptance": [{"id": i, "text": text} for i, text in feature.acceptance],
    }
    fields = {key: value for key, value in fields.items() if value}
    body = [f"Imported from {label}. Nobody has reviewed it.", ""]
    body += [f"- Source: `{rel}`" for rel in feature.sources]
    target = f"features/{project}/{feature_id}-{_slug(feature.name)}.md"
    return _record(target, Feature.model_validate(fields), fields, body)


def _patches(
    path: Path, workspace: Path, features: list[ProposedFeature], label: str, options: PlanOptions
) -> str:
    count = sum(len(feature.tasks) for feature in features)
    if count > MAX_TASKS:
        raise TaskFileError(path, "plan", f"more than {MAX_TASKS} tasks; choose some with --only")
    feature_ids = _next_ids(workspace, "features", options.project, path, len(features))
    task_ids = iter(_next_ids(workspace, "tasks", options.project, path, count) if count else [])
    parts = []
    for feature, feature_id in zip(features, feature_ids, strict=True):
        own = [next(task_ids) for _ in feature.tasks]
        parts.append(_feature_patch(feature, feature_id, own, label, options.project))
        parts += [
            _task_patch(task, task_id, feature.name, label, options)
            for task, task_id in zip(feature.tasks, own, strict=True)
        ]
    return "".join(parts)


def plan_patch(path: Path, workspace: Path, options: PlanOptions) -> tuple[str, list[str]]:
    """Return the patch and the list of source content it leaves out."""
    _check_options(path, options)
    notes = Notes()
    try:
        with open_directory(path) as fd:
            plan = PlanFolder(path, fd)
            source_format = _format(plan, options.source_format)
            features = _read(plan, source_format, options, notes)
    except OSError:
        raise TaskFileError(path, "plan", "cannot read the folder, or it is a symlink") from None
    if options.owner is None:
        for feature in features:
            for task in feature.tasks:
                reason = "tasks need a person and an initiative; give --owner and --initiative"
                notes.add(task.source, reason, line=task.lines[0], title=task.title)
            feature.tasks = []
    try:
        with open_directory(workspace):
            pass
    except OSError:
        raise TaskFileError(path, "workspace", "cannot open the workspace") from None
    try:
        patch = _patches(path, workspace, features, _LABELS[source_format], options)
    except ValidationError:
        raise TaskFileError(path, "plan", "a mapped record is not valid") from None
    return patch, notes.lines
