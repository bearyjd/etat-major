"""Turn a pasted research answer into an unreviewed local artifact."""

import os
import re
from datetime import date
from itertools import islice
from pathlib import Path
from unicodedata import category
from urllib.parse import urlsplit

import yaml
from pydantic import BaseModel, ConfigDict, ValidationError, field_validator

from etat_major.localfiles import open_directory, read_text, write_new_text
from etat_major.proposal_input import new_file_patch, next_free_id, record_names, used_ids
from etat_major.records import (
    Capability,
    Evidence,
    Finding,
    ResearchArtifact,
    Source,
    SourceKind,
    Text,
    Url,
)
from etat_major.research_brief import _contains_sensitive
from etat_major.taskfile import TaskFileError, first_error
from etat_major.text_safety import is_control

_FIELDS = {
    "claim": "Claim",
    "url": "Source URL",
    "date": "Date",
    "kind": "Kind",
    "evidence": "Evidence",
    "conflicts": "Conflicts",
    "not_verified": "Not verified",
}
_CAPABILITY = "Capability"  # optional last line of a block
_BLANKABLE = {"url", "date", "conflicts", "not_verified", "capability"}
_FINDING_ID = r"F[1-9][0-9]*"
_EXISTS = "a research file with this ID already exists"
_HUMAN_ONLY_FIELDS = frozenset({"approved", "reviewed", "decided_by", "accepted_by", "accepted_on"})


class _AnswerFinding(BaseModel):
    model_config = ConfigDict(frozen=True)

    claim: Text
    url: Url | None
    date: date | None
    kind: SourceKind
    evidence: Evidence
    conflicts: str | None
    not_verified: str | None
    capability: Capability | None = None

    @field_validator("capability")
    @classmethod
    def _reject_sensitive(cls, value: str | None) -> str | None:
        if value is not None and _contains_sensitive(value, prose=True):
            raise ValueError("redaction check found sensitive content")
        return value

    @field_validator("url")
    @classmethod
    def _reject_credentials(cls, value: str | None) -> str | None:
        if value is not None and urlsplit(value).username is not None:
            raise ValueError("source URL must not contain credentials")
        return value

    @field_validator("date", mode="before")
    @classmethod
    def _iso_date(cls, value: str | None) -> date | None:
        if value is None:
            return None
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            raise ValueError("expected a date in YYYY-MM-DD format")
        return date.fromisoformat(value)

    def source(self) -> Source | None:
        if self.url is None or self.date is None:
            return None
        return Source(url=self.url, date=self.date, kind=self.kind, evidence=self.evidence)


def _field_value(path: Path, lines: list[str], index: int, field: str) -> str:
    prefix = f"{field}:"
    if index >= len(lines) or not lines[index].startswith(prefix):
        raise TaskFileError(path, field, f"line {index + 1}: expected {prefix}")
    text = lines[index][len(prefix) :]
    if any(is_control(c) or category(c) in {"Zl", "Zp", "Co"} for c in text):
        raise TaskFileError(path, field, f"line {index + 1}: unsafe characters are forbidden")
    if "<" in text or ">" in text:
        raise TaskFileError(path, field, f"line {index + 1}: angle brackets are forbidden")
    return text.strip()


def _parse_block(path: Path, lines: list[str], heading: int) -> tuple[_AnswerFinding, int]:
    """Return the finding under a heading and the index of the line after its block."""
    fields = dict(_FIELDS)
    end = heading + len(_FIELDS) + 1
    if end < len(lines) and lines[end].startswith(f"{_CAPABILITY}:"):
        fields["capability"] = _CAPABILITY
        end += 1
    data = {}
    for index, (name, field) in enumerate(fields.items(), heading + 1):
        value = _field_value(path, lines, index, field)
        data[name] = None if name in _BLANKABLE and value in {"", "not found"} else value
    try:
        return _AnswerFinding.model_validate(data), end
    except ValidationError as exc:
        error = first_error(path, exc)
        field = error.field or "claim"
        line = heading + 2 + list(fields).index(field)
        raise TaskFileError(path, fields[field], f"line {line}: {error.message}") from None


def _parse_answer(path: Path, text: str) -> dict[str, tuple[int, _AnswerFinding]]:
    lines = text.split("\n")
    blocks = {}
    index = 0
    while index < len(lines):
        if not lines[index].strip(" "):
            index += 1
            continue
        heading = re.fullmatch(rf"### ({_FINDING_ID})", lines[index])
        if not heading:
            raise TaskFileError(path, "heading", f"line {index + 1}: expected ### F<n>")
        record_id = heading[1].lower()
        if record_id in blocks:
            raise TaskFileError(path, "heading", f"line {index + 1}: duplicate finding ID")
        line = index + 1
        block, index = _parse_block(path, lines, index)
        blocks[record_id] = (line, block)
    if not blocks:
        raise TaskFileError(path, "heading", "line 1: expected at least one finding")
    return blocks


def _conflict_refs(text: str | None) -> tuple[str, ...]:
    if text and re.fullmatch(rf"{_FINDING_ID}(?:, *{_FINDING_ID})*", text):
        return tuple(dict.fromkeys(part.strip().lower() for part in text.split(",")))
    return ()


def _artifact(path: Path, record_id: str, text: str) -> ResearchArtifact:
    blocks = _parse_answer(path, text)
    sources, findings, unresolved = {}, [], []
    for finding_id, (line, block) in blocks.items():
        source = block.source()
        if source:
            sources.setdefault((source.url, source.date, source.kind, source.evidence), source)
        conflicts = _conflict_refs(block.conflicts)
        if any(ref == finding_id or ref not in blocks for ref in conflicts):
            raise TaskFileError(
                path, "Conflicts", f"line {line + 6}: expected IDs of other findings"
            )
        if block.conflicts and not conflicts:
            unresolved.append(f"{finding_id} conflicts: {block.conflicts}")
        if block.not_verified:
            unresolved.append(f"{finding_id}: {block.not_verified}")
        findings.append(
            Finding(
                id=finding_id,
                text=block.claim,
                source=block.url,
                source_date_missing=True if block.url and not block.date else None,
                evidence=block.evidence if source else "unverified",
                conflicts_with=conflicts,
                capability=block.capability,
            )
        )
    return ResearchArtifact(
        id=record_id,
        title="ChatGPT research",
        status="unreviewed",
        provenance="ai-generated",
        collected_by="chatgpt",
        sources=tuple(sources.values()),
        findings=tuple(findings),
        unresolved=tuple(unresolved),
    )


def _read_answer(path: Path) -> str:
    try:
        with open_directory(path.parent) as fd:
            return read_text(path, 1, dir_fd=fd)
    except (OSError, ValueError) as exc:
        detail = exc.strerror if isinstance(exc, OSError) else str(exc)
        raise TaskFileError(path, "file", detail or "cannot read answer") from None


def _write_artifact(workspace: Path, out: Path, research_id: str, text: str) -> None:
    try:
        with open_directory(workspace) as root:
            try:
                os.mkdir("research", dir_fd=root)
            except FileExistsError:
                pass
            with open_directory(Path("research"), root) as fd:
                with os.scandir(fd) as entries:
                    names = [entry.name for entry in islice(entries, 2001)]
                if len(names) > 2000:
                    raise ValueError("research directory exceeds 2000 entries")
                if any(
                    name.endswith(".md") and name[:-3].split("-", 1)[0] == research_id
                    for name in names
                ):
                    raise FileExistsError
                write_new_text(out, text, dir_fd=fd)
    except FileExistsError:
        raise TaskFileError(out, "id", _EXISTS) from None
    except (OSError, ValueError) as exc:
        detail = exc.strerror if isinstance(exc, OSError) else str(exc)
        raise TaskFileError(out, "file", detail or "cannot write artifact") from None


def _check_draft_fields(path: Path, value: object) -> None:
    if isinstance(value, dict):
        if value.keys() & _HUMAN_ONLY_FIELDS or value.get("status", "unreviewed") != "unreviewed":
            raise TaskFileError(path, "frontmatter", "expected draft-only metadata")
        for item in value.values():
            _check_draft_fields(path, item)
    elif isinstance(value, list):
        for item in value:
            _check_draft_fields(path, item)


def _render(answer: Path, research_id: str) -> tuple[Path, str]:
    """Return the file name and the exact text a real import writes."""
    if not re.fullmatch(r"[0-9]{4}", research_id):
        raise TaskFileError(answer, "id", "expected four ASCII digits")
    artifact = _artifact(answer, research_id, _read_answer(answer))
    fields = artifact.model_dump(mode="json", exclude_none=True)
    _check_draft_fields(answer, fields)
    metadata = yaml.safe_dump(fields, sort_keys=False, allow_unicode=True)
    return Path(f"{research_id}-chatgpt-research.md"), f"---\n{metadata}---\n"


def import_answer(answer: Path, workspace: Path, research_id: str) -> None:
    """Read a bounded answer and exclusively publish its draft research file."""
    out, text = _render(answer, research_id)
    _write_artifact(workspace, out, research_id, text)


def preview_import(answer: Path, workspace: Path, research_id: str | None) -> str:
    """Return the patch a real import would create; nothing is written."""
    names = record_names(workspace, "research", answer)
    if research_id is None:
        research_id = next_free_id(names)
    elif research_id in used_ids(names):
        raise TaskFileError(Path(f"{research_id}-chatgpt-research.md"), "id", _EXISTS)
    out, text = _render(answer, research_id)
    return new_file_patch(f"research/{out}", text)
