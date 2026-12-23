"""Turn a bounded proposal for one existing milestone into a patch for Git review.

Nothing is written. The proposal names the milestone revision the author saw,
and the command refuses with a stale error when the record has changed since.
"""

import hashlib
import json
import re
from datetime import date
from difflib import unified_diff
from pathlib import Path

from pydantic import ValidationError

from etat_major.frontmatter_edit import edit_frontmatter
from etat_major.localfiles import directory_names, open_directory, read_text, read_text_kib
from etat_major.planning import Checkpoint, Milestone
from etat_major.planning_issues import planning_text
from etat_major.refs import PROJECT_ID
from etat_major.research_brief import _contains_sensitive
from etat_major.roadmap_preview import _unique_object, _validate_values
from etat_major.taskfile import TaskFileError, load_frontmatter_model, split_frontmatter
from etat_major.workspace import _DIRECTORY_LIMIT

SCHEMA = "etat-major/milestone-proposal@1"
_TOP = frozenset(("schema", "milestone", "base", "set"))
_SETTABLE = ("horizon", "outcome", "target_date", "checkpoints")
_MILESTONE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}")
_BASE = re.compile(r"[0-9a-f]{16}")


class StaleMilestone(TaskFileError):
    """The milestone changed after the export the proposal was based on."""


def milestone_revision(milestone: Milestone) -> str:
    """Return a short digest of the authored fields and body, equal for equal records."""
    content = milestone.model_dump(mode="json", exclude={"warnings"})
    text = json.dumps(content, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def exported_checkpoint(checkpoint: Checkpoint) -> tuple[str, str]:
    """Return a checkpoint's id and title as the roadmap export shows them."""
    return planning_text(checkpoint.id, limit=32), planning_text(checkpoint.title, limit=256)


def read_json(path: Path) -> object:
    """Read a JSON file of at most 64 KiB that repeats no key."""
    try:
        with open_directory(path.parent) as fd:
            text = read_text_kib(path, 64, dir_fd=fd)
    except (OSError, ValueError):
        raise TaskFileError(path, "file", "cannot read a regular JSON file up to 64 KiB") from None
    try:
        return json.loads(text, object_pairs_hook=_unique_object)
    except json.JSONDecodeError as exc:
        raise TaskFileError(path, "json", f"invalid JSON at line {exc.lineno}") from None
    except (RecursionError, ValueError):
        raise TaskFileError(path, "json", "invalid JSON or duplicate key") from None


def checked_milestone_proposal(path: Path, data: object) -> dict:
    """Return the proposal when its keys and values are allowed."""
    if not isinstance(data, dict) or data.keys() != _TOP:
        raise TaskFileError(path, "json", "expected schema, milestone, base and set")
    if data["schema"] != SCHEMA:
        raise TaskFileError(path, "schema", f"expected {SCHEMA}")
    if not isinstance(data["milestone"], str) or not _MILESTONE_ID.fullmatch(data["milestone"]):
        raise TaskFileError(path, "milestone", "expected a milestone id")
    if not isinstance(data["base"], str) or not _BASE.fullmatch(data["base"]):
        raise TaskFileError(path, "base", "expected the 16-character revision from the export")
    changes = data["set"]
    if not isinstance(changes, dict) or not changes:
        raise TaskFileError(path, "set", "expected at least one field to change")
    unknown = changes.keys() - set(_SETTABLE)
    if unknown:
        raise TaskFileError(path, f"set.{min(unknown)}", "unsupported field")
    for field, value in changes.items():
        if field == "target_date" and value is None:
            continue
        _validate_values(path, f"set.{field}", value)
    return data


def _find(
    workspace: Path, project: str, milestone_id: str, source: Path
) -> tuple[str, str, Milestone]:
    """Return the file name, its text and the parsed record from the project directory."""
    try:
        with (
            open_directory(workspace) as root_fd,
            open_directory(Path("milestones"), root_fd) as parent_fd,
            open_directory(Path(project), parent_fd) as fd,
        ):
            names = directory_names(fd, _DIRECTORY_LIMIT, stop_at_limit=True)
            if len(names) > _DIRECTORY_LIMIT:
                raise TaskFileError(
                    source, "milestone", "project directory exceeds the entry limit"
                )
            matches = [
                n for n in names if n.endswith(".md") and n[:-3].split("-", 1)[0] == milestone_id
            ]
            if len(matches) != 1:
                raise TaskFileError(source, "milestone", "milestone does not resolve to one file")
            name = matches[0]
            if not re.fullmatch(r"[A-Za-z0-9._-]+", name):
                raise TaskFileError(source, "milestone", "file name has unsupported characters")
            text = read_text(Path(name), 1, dir_fd=fd)
            milestone = load_frontmatter_model(
                Path(project) / name, Milestone, filename_prefix=True, include_body=True, text=text
            )
    except TaskFileError:
        raise
    except (OSError, ValueError):
        raise TaskFileError(source, "milestone", "cannot read the milestone record") from None
    return name, text, milestone


def _check_checkpoints(path: Path, current: Milestone) -> None:
    """Refuse to replace checkpoints the export did not show as stored.

    A proposal replaces the whole list and is built from the export, so it would shorten
    or redact entries nobody chose to change.
    """
    if any(exported_checkpoint(item) != (item.id, item.title) for item in current.checkpoints):
        raise TaskFileError(
            path,
            "set.checkpoints",
            "the export does not show an existing entry as stored (it is cut, redacted or "
            "escaped); edit the file in Git instead",
        )


def check_project(path: Path, project: str) -> None:
    """Refuse a project name that is unsafe in a path or a patch."""
    if (
        project == "drafts"
        or len(project) > 128
        or not re.fullmatch(PROJECT_ID, project)
        or _contains_sensitive(project)
    ):
        raise TaskFileError(path, "project", "expected a safe project identifier")


def milestone_patch(
    path: Path, workspace: Path, project: str, *, content: object | None = None
) -> str:
    """Return a patch that applies the proposal, or raise without writing anything.

    `content` is the parsed file, when the caller has already read it.
    """
    check_project(path, project)
    data = checked_milestone_proposal(path, read_json(path) if content is None else content)
    name, text, current = _find(workspace, project, data["milestone"], path)
    if milestone_revision(current) != data["base"]:
        raise StaleMilestone(
            path,
            "base",
            "stale: the milestone changed after the export this proposal was based on; "
            "export again and review the current record",
        )
    if "checkpoints" in data["set"]:
        _check_checkpoints(path, current)
    meta, body = split_frontmatter(text, path)
    changes: dict = {}
    for field, value in data["set"].items():
        if field == "target_date":
            # Keep it a YAML date, like the existing records, rather than a quoted string.
            try:
                changes[field] = None if value is None else date.fromisoformat(value)
            except (TypeError, ValueError):
                raise TaskFileError(path, "set.target_date", "invalid value") from None
        else:
            changes[field] = value
    updated = {**meta, **changes}
    updated = {k: v for k, v in updated.items() if v is not None}
    try:
        Milestone.model_validate({**updated, "body": body})
    except ValidationError as exc:
        location = exc.errors(include_input=False, include_url=False)[0]["loc"]
        field = location[0] if location and location[0] in _SETTABLE else "record"
        raise TaskFileError(path, f"set.{field}", "invalid value") from None
    if {k: updated.get(k) for k in _SETTABLE} == {k: meta.get(k) for k in _SETTABLE}:
        raise TaskFileError(path, "set", "the proposal does not change the milestone")
    after = edit_frontmatter(text, path, changes)
    target = f"milestones/{project}/{name}"
    lines = unified_diff(
        text.splitlines(keepends=True),
        after.splitlines(keepends=True),
        f"a/{target}",
        f"b/{target}",
    )
    return f"diff --git a/{target} b/{target}\n" + "".join(lines)
