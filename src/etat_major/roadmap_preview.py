"""Validate a pasted roadmap proposal and render a patch for maintainer review."""

import json
import re
from collections import Counter
from difflib import unified_diff
from pathlib import Path
from typing import Literal
from unicodedata import category, normalize

import yaml
from pydantic import ValidationError

from etat_major.localfiles import directory_names, open_directory, read_text_kib
from etat_major.planning import Milestone
from etat_major.records import Feature
from etat_major.refs import PROJECT_ID, Ref
from etat_major.research_brief import _contains_sensitive
from etat_major.taskfile import TaskFileError
from etat_major.text_safety import is_invisible, safe
from etat_major.workspace import _DIRECTORY_LIMIT, Workspace, load_workspace

_SECTIONS = ("milestones", "features")
_MILESTONE_FIELDS = frozenset(("id", "title", "horizon", "outcome", "target_date", "checkpoints"))
_FEATURE_FIELDS = frozenset(
    ("id", "title", "problem", "outcome", "milestones", "research", "acceptance")
)
_MAX_RECORDS = 20
Section = Literal["milestones", "features"]


def _plain_spaces(value: object) -> object:
    """Turn NBSP, narrow NBSP and other Zs separators into plain spaces (French typography)."""
    if isinstance(value, str):
        return "".join(" " if category(c) == "Zs" else c for c in value)
    if isinstance(value, list):
        return [_plain_spaces(item) for item in value]
    return value


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = {key: _plain_spaces(value) for key, value in pairs}
    if len(result) != len(pairs):
        raise ValueError("duplicate JSON key")
    return result


def _read_proposal(path: Path) -> dict:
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
    if not isinstance(data, dict) or data.keys() != set(_SECTIONS):
        raise TaskFileError(path, "json", "expected milestones and features arrays")
    for section in _SECTIONS:
        rows = data[section]
        if not isinstance(rows, list) or len(rows) > _MAX_RECORDS:
            raise TaskFileError(path, section, f"expected at most {_MAX_RECORDS} records")
    if not any(data.values()):
        raise TaskFileError(path, "json", "expected at least one proposal")
    return data


def _validate_values(path: Path, field: str, value: object, depth: int = 0) -> None:
    if depth > 3:
        raise TaskFileError(path, field, "unexpected nesting")
    if isinstance(value, str):
        if len(value) > 1000 or not value.strip() or safe(value) != value:
            raise TaskFileError(path, field, "expected single-line text up to 1000 characters")
        if any(is_invisible(char) for char in value):
            raise TaskFileError(path, field, "contains an invisible character; remove it")
        if normalize("NFC", value) != value:
            raise TaskFileError(path, field, "text is not in NFC form; recompose accents")
        prose = not field.endswith((".research", ".milestones"))
        if _contains_sensitive(value, prose=prose):
            raise TaskFileError(path, field, "redaction check found sensitive content")
    elif isinstance(value, list):
        if len(value) > _MAX_RECORDS:
            raise TaskFileError(path, field, f"expected at most {_MAX_RECORDS} entries")
        for item in value:
            _validate_values(path, field, item, depth + 1)
    elif isinstance(value, dict):
        if field.endswith(".checkpoints"):
            if depth != 1 or value.keys() != {"id", "title", "proof"}:
                raise TaskFileError(
                    path, field, "expected a checkpoints array of entries with id, title and proof"
                )
        elif depth != 1 or not field.endswith(".acceptance") or value.keys() != {"id", "text"}:
            raise TaskFileError(path, field, "expected acceptance entries with id and text")
        for item in value.values():
            _validate_values(path, field, item, depth + 1)
    else:
        raise TaskFileError(path, field, "expected text, an array, or an acceptance entry")


def _record[T: (Feature, Milestone)](
    path: Path, section: Section, index: int, row: object, project: str, model: type[T]
) -> T:
    prefix = f"{section}.{index}"
    allowed = _FEATURE_FIELDS if section == "features" else _MILESTONE_FIELDS
    if not isinstance(row, dict):
        raise TaskFileError(path, prefix, "expected an object")
    unknown = row.keys() - allowed
    if unknown:
        field = min(unknown)
        suffix = f".{field}" if field in {"accepted_by", "accepted_on", "status", "project"} else ""
        raise TaskFileError(path, prefix + suffix, "unsupported field")
    for field, value in row.items():
        _validate_values(path, f"{prefix}.{field}", value)
    try:
        if section == "features":
            row = {**row, "project": project, "status": "proposed"}
        return model.model_validate(row)
    except ValidationError as exc:
        location = exc.errors(include_input=False, include_url=False)[0]["loc"]
        field = location[0] if location and location[0] in allowed else "record"
        raise TaskFileError(
            path, f"{prefix}.{field}", "invalid value or required field missing"
        ) from None


def _existing_ids(
    workspace: Path, section: Section, project: str, path: Path, added: int
) -> set[str]:
    try:
        with open_directory(workspace) as root_fd, open_directory(Path(section), root_fd) as fd:
            projects = directory_names(fd, _DIRECTORY_LIMIT, stop_at_limit=True)
            if len(projects) > _DIRECTORY_LIMIT or (
                len(projects) == _DIRECTORY_LIMIT and project not in projects
            ):
                raise TaskFileError(path, section, "project collection exceeds the entry limit")
            with open_directory(Path(project), fd) as project_fd:
                names = directory_names(project_fd, _DIRECTORY_LIMIT, stop_at_limit=True)
    except FileNotFoundError:
        return set()
    except TaskFileError:
        raise
    except (OSError, ValueError):
        raise TaskFileError(path, section, "cannot inspect project record directory") from None
    if len(names) + added > _DIRECTORY_LIMIT:
        raise TaskFileError(
            path, section, "proposed records exceed the project directory entry limit"
        )
    return {name[:-3].split("-", 1)[0] for name in names if name.endswith(".md")}


def _records[T: (Feature, Milestone)](
    path: Path, section: Section, rows: list, workspace: Path, project: str, model: type[T]
) -> list[T]:
    if not rows:
        return []
    ids = _existing_ids(workspace, section, project, path, len(rows))
    records = []
    for index, row in enumerate(rows):
        record = _record(path, section, index, row, project, model)
        if len(record.id) > 32:
            raise TaskFileError(path, f"{section}.{index}.id", "id exceeds 32 characters")
        if record.id in ids:
            raise TaskFileError(path, f"{section}.{index}.id", "id already exists")
        ids.add(record.id)
        records.append(record)
    return records


def _validate_research_links(
    path: Path, field: str, ws: Workspace, refs: tuple[Ref, ...], research_ids: Counter[str]
) -> None:
    for ref in refs:
        count = research_ids[ref.id]
        if count == 1 and ref.fragment is not None:
            research = ws.get_research(ref.id)
            count = sum(f.id == ref.fragment for f in research.findings) if research else 0
        if count > 1:
            raise TaskFileError(path, field, "ambiguous research reference")
        if count == 0:
            raise TaskFileError(path, field, "research does not resolve")


def _validate_links(
    path: Path,
    workspace: Path,
    project: str,
    features: list[Feature],
    milestones: list[Milestone],
) -> None:
    try:
        ws = load_workspace(workspace)
    except TaskFileError:
        raise TaskFileError(path, "workspace", "cannot load workspace") from None
    milestone_ids = Counter(record.id for record in milestones)
    milestone_ids.update(record.id for owner, record in ws.milestones if owner == project)
    research_ids = Counter(record.id for record in ws.research)
    for index, feature in enumerate(features):
        if any(ref.project != project for ref in feature.milestones):
            raise TaskFileError(path, f"features.{index}.milestones", "expected the same project")
        if any(milestone_ids[ref.id] > 1 for ref in feature.milestones):
            raise TaskFileError(
                path, f"features.{index}.milestones", "ambiguous milestone reference"
            )
        if any(ref.id not in milestone_ids for ref in feature.milestones):
            raise TaskFileError(path, f"features.{index}.milestones", "milestone does not resolve")
        _validate_research_links(
            path, f"features.{index}.research", ws, feature.research, research_ids
        )
        if len({item.id for item in feature.acceptance}) != len(feature.acceptance):
            raise TaskFileError(path, f"features.{index}.acceptance", "duplicate acceptance id")


def _patch(section: Section, project: str, record: Feature | Milestone) -> str:
    fields = record.model_dump(
        mode="json", exclude_none=True, exclude_defaults=True, exclude={"body", "warnings"}
    )
    if isinstance(record, Feature):
        fields.update(
            research=[str(ref) for ref in record.research],
            milestones=[str(ref) for ref in record.milestones],
        )
    frontmatter = yaml.safe_dump(fields, sort_keys=False, allow_unicode=True)
    target = f"{section}/{project}/{record.id}-roadmap.md"
    lines = unified_diff(
        [], f"---\n{frontmatter}---\n".splitlines(keepends=True), "/dev/null", f"b/{target}"
    )
    return f"diff --git a/{target} b/{target}\nnew file mode 100644\n" + "".join(lines)


def roadmap_preview(path: Path, workspace: Path, project: str) -> str:
    """Return a patch only after all records and their references validate."""
    if (
        project == "drafts"
        or len(project) > 128
        or not re.fullmatch(PROJECT_ID, project)
        or _contains_sensitive(project)
    ):
        raise TaskFileError(path, "project", "expected a safe project identifier")
    data = _read_proposal(path)
    milestones = _records(path, "milestones", data["milestones"], workspace, project, Milestone)
    features = _records(path, "features", data["features"], workspace, project, Feature)
    _validate_links(path, workspace, project, features, milestones)
    return "".join(
        [
            *(_patch("milestones", project, record) for record in milestones),
            *(_patch("features", project, record) for record in features),
        ]
    )
