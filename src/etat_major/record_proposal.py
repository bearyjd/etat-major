"""Turn a bounded proposal for one task or feature into a patch for Git review.

Tasks may change their acceptance items, their dependencies (the blockers Planning
derives) and a stored status of draft, ready or blocked. Features may change their
acceptance items. Nothing here can mark work done or record acceptance: a done task
and an accepted feature are refused, and neither `done` nor `accepted_*` is settable.
Nothing is written, and a record that changed since the export is refused as stale.
"""

import hashlib
import json
import re
from difflib import unified_diff
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ValidationError

from etat_major.frontmatter_edit import edit_frontmatter
from etat_major.localfiles import directory_names, open_directory, read_text, read_text_kib
from etat_major.milestone_proposal import StaleMilestone
from etat_major.records import Feature
from etat_major.refs import PROJECT_ID
from etat_major.research_brief import _contains_sensitive
from etat_major.roadmap_preview import _unique_object, _validate_values
from etat_major.taskfile import (
    Task,
    TaskFileError,
    parse_task,
    split_frontmatter,
    validate_markdown_model,
)
from etat_major.workspace import _DIRECTORY_LIMIT

SCHEMA = "etat-major/record-proposal@1"
_TOP = frozenset(("schema", "kind", "record", "base", "set"))
_SETTABLE = {
    "task": ("acceptance", "depends_on", "status"),
    "feature": ("acceptance",),
}
_RECORD_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}")
_BASE = re.compile(r"[0-9a-f]{16}")
_STATUSES = ("draft", "ready", "blocked")
_MAX_ITEMS = 20
Kind = Literal["task", "feature"]


class StaleRecord(StaleMilestone):
    """The record changed after the export the proposal was based on."""


def record_revision(record: BaseModel) -> str:
    """Return a short digest of the authored fields, equal for equal records."""
    content = record.model_dump(mode="json", exclude={"warnings"})
    text = json.dumps(content, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _read(path: Path) -> dict:
    try:
        with open_directory(path.parent) as fd:
            text = read_text_kib(path, 64, dir_fd=fd)
    except (OSError, ValueError):
        raise TaskFileError(path, "file", "cannot read a regular JSON file up to 64 KiB") from None
    try:
        data = json.loads(text, object_pairs_hook=_unique_object)
    except json.JSONDecodeError as exc:
        raise TaskFileError(path, "json", f"invalid JSON at line {exc.lineno}") from None
    except (RecursionError, ValueError):
        raise TaskFileError(path, "json", "invalid JSON or duplicate key") from None
    if not isinstance(data, dict) or data.keys() != _TOP:
        raise TaskFileError(path, "json", "expected schema, kind, record, base and set")
    if data["schema"] != SCHEMA:
        raise TaskFileError(path, "schema", f"expected {SCHEMA}")
    if not isinstance(data["kind"], str) or data["kind"] not in _SETTABLE:
        raise TaskFileError(path, "kind", "expected task or feature")
    if not isinstance(data["record"], str) or not _RECORD_ID.fullmatch(data["record"]):
        raise TaskFileError(path, "record", "expected a record id")
    if not isinstance(data["base"], str) or not _BASE.fullmatch(data["base"]):
        raise TaskFileError(path, "base", "expected the 16-character revision from the export")
    changes = data["set"]
    if not isinstance(changes, dict) or not changes:
        raise TaskFileError(path, "set", "expected at least one field to change")
    unknown = changes.keys() - set(_SETTABLE[data["kind"]])
    if unknown:
        raise TaskFileError(path, f"set.{min(unknown)}", "unsupported field")
    for field, value in changes.items():
        _validate_values(path, f"set.{field}", value)
        if isinstance(value, list) and len(value) > _MAX_ITEMS:
            raise TaskFileError(path, f"set.{field}", f"expected at most {_MAX_ITEMS} entries")
    if "status" in changes and changes["status"] not in _STATUSES:
        raise TaskFileError(path, "set.status", "expected draft, ready or blocked")
    return data


_SAFE_NAME = re.compile(r"[A-Za-z0-9._-]+")


def _find(workspace: Path, kind: Kind, project: str, record_id: str, source: Path):
    """Return the file name, its text and the parsed record from the project directory."""
    collection = f"{kind}s"
    try:
        with (
            open_directory(workspace) as root_fd,
            open_directory(Path(collection), root_fd) as parent_fd,
            open_directory(Path(project), parent_fd) as fd,
        ):
            names = directory_names(fd, _DIRECTORY_LIMIT, stop_at_limit=True)
            if len(names) > _DIRECTORY_LIMIT:
                raise TaskFileError(source, "record", "project directory exceeds the entry limit")
            matches = [
                n for n in names if n.endswith(".md") and n[:-3].split("-", 1)[0] == record_id
            ]
            if len(matches) != 1:
                raise TaskFileError(source, "record", "record does not resolve to one file")
            name = matches[0]
            if not _SAFE_NAME.fullmatch(name):
                raise TaskFileError(source, "record", "file name has unsupported characters")
            text = read_text(Path(name), 1, dir_fd=fd)
            record = validate_markdown_model(
                text,
                Path(project) / name,
                Task if kind == "task" else Feature,
                filename_prefix=True,
                include_body=kind == "task",
            )
            others = _dependency_graph(fd, names, name) if kind == "task" else {}
    except TaskFileError:
        raise
    except (OSError, ValueError):
        raise TaskFileError(source, "record", "cannot read the record") from None
    return name, text, record, others


def _dependency_graph(fd: int, names: list[str], own: str) -> dict[str, tuple[str, ...]]:
    graph: dict[str, tuple[str, ...]] = {}
    for name in names:
        if name.endswith(".md") and name != own:
            try:
                task = parse_task(Path(name), dir_fd=fd)
            except (TaskFileError, OSError, ValueError):
                # A broken sibling cannot be a dependency; it must not block this proposal.
                continue
            graph[task.id] = task.depends_on
    return graph


def _check_dependencies(path: Path, own: str, wanted: list, graph: dict) -> None:
    for dep in wanted:
        if not isinstance(dep, str):
            raise TaskFileError(path, "set.depends_on", "expected task ids as strings")
        if dep == own:
            raise TaskFileError(path, "set.depends_on", "a task cannot depend on itself")
        if dep not in graph:
            raise TaskFileError(path, "set.depends_on", "dependency does not resolve")
    proposed = {**graph, own: tuple(wanted)}
    seen: set[str] = set()
    stack = [*wanted]
    while stack:
        node = stack.pop()
        if node == own:
            raise TaskFileError(path, "set.depends_on", "dependencies would form a cycle")
        if node in seen:
            continue
        seen.add(node)
        stack.extend(proposed.get(node, ()))


def _check_lists(path: Path, current: BaseModel, changes: dict) -> None:
    """Refuse proposals the export cannot represent faithfully or that repeat an entry."""
    for field in ("acceptance", "depends_on"):
        if field in changes and len(getattr(current, field, ())) > _MAX_ITEMS:
            raise TaskFileError(
                path,
                f"set.{field}",
                f"the record has more than {_MAX_ITEMS} entries, which the export cuts off; "
                "edit the file in Git instead",
            )
    wanted = changes.get("acceptance")
    if isinstance(wanted, list):
        keys = [i.get("id") if isinstance(i, dict) else i for i in wanted]
        if any(isinstance(k, (str, int)) and keys.count(k) > 1 for k in keys):
            raise TaskFileError(path, "set.acceptance", "duplicate acceptance entry")
    deps = changes.get("depends_on")
    if isinstance(deps, list) and any(isinstance(d, str) and deps.count(d) > 1 for d in deps):
        raise TaskFileError(path, "set.depends_on", "duplicate task id")


def record_patch(path: Path, workspace: Path, project: str) -> str:
    """Return a patch that applies the proposal, or raise without writing anything."""
    if (
        project == "drafts"
        or len(project) > 128
        or not re.fullmatch(PROJECT_ID, project)
        or _contains_sensitive(project)
    ):
        raise TaskFileError(path, "project", "expected a safe project identifier")
    data = _read(path)
    kind: Kind = data["kind"]
    name, text, current, graph = _find(workspace, kind, project, data["record"], path)
    if record_revision(current) != data["base"]:
        raise StaleRecord(
            path,
            "base",
            f"stale: the {kind} changed after the export this proposal was based on; "
            "export again and review the current record",
        )
    if isinstance(current, Task) and current.status == "done":
        raise TaskFileError(path, "record", "a done task records human acceptance")
    if isinstance(current, Feature) and current.accepted_by is not None:
        raise TaskFileError(path, "record", "an accepted feature records human acceptance")
    changes = data["set"]
    _check_lists(path, current, changes)
    if "depends_on" in changes:
        _check_dependencies(path, current.id, changes["depends_on"], graph)
    meta, body = split_frontmatter(text, path)
    updated = {**meta, **changes}
    model = Task if kind == "task" else Feature
    try:
        model.model_validate({**updated, **({"body": body} if kind == "task" else {})})
    except ValidationError as exc:
        location = exc.errors(include_input=False, include_url=False)[0]["loc"]
        field = location[0] if location and location[0] in _SETTABLE[kind] else "record"
        raise TaskFileError(path, f"set.{field}", "invalid value") from None
    if {k: updated.get(k) for k in _SETTABLE[kind]} == {k: meta.get(k) for k in _SETTABLE[kind]}:
        raise TaskFileError(path, "set", "the proposal does not change the record")
    after = edit_frontmatter(text, path, changes)
    target = f"{kind}s/{project}/{name}"
    lines = unified_diff(
        text.splitlines(keepends=True),
        after.splitlines(keepends=True),
        f"a/{target}",
        f"b/{target}",
    )
    return f"diff --git a/{target} b/{target}\n" + "".join(lines)
