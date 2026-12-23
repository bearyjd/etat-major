"""Prepare a person's source review of one research record as a patch for Git review.

Nothing is written. The patch records who reviewed the sources and when (both given by
the person), the evidence class the person chose for each finding they checked, and the
publication date they found for a finding whose URL had none. It never changes `status`:
`reviewed` is a person's own edit, made where they apply the patch. It never adds or
changes a source URL, and a finding with no URL stays `unverified`.
"""

import hashlib
import json
import re
from datetime import date
from pathlib import Path
from typing import get_args

from pydantic import TypeAdapter, ValidationError

from etat_major.frontmatter_edit import edit_frontmatter
from etat_major.localfiles import open_directory, read_text
from etat_major.milestone_proposal import StaleMilestone
from etat_major.proposal_input import (
    edit_patch,
    object_list,
    read_proposal,
    record_names,
    text_value,
)
from etat_major.records import Evidence, ResearchArtifact, SourceKind
from etat_major.taskfile import TaskFileError, load_frontmatter_model, split_frontmatter

SCHEMA = "etat-major/research-review-proposal@1"
_REQUIRED = {"schema", "research", "base", "reviewer", "reviewed_on", "findings"}
_FINDING_KEYS = {"id", "evidence"}
_FINDING_OPTIONAL = {"date", "kind"}
_BASE = re.compile(r"[0-9a-f]{16}")
_ID = re.compile(r"[0-9]{4}")
_SAFE_NAME = re.compile(r"[A-Za-z0-9._-]+")
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
# Reads a stored source date as the record model does: YAML gives a string for a quoted date.
_STORED_DATE = TypeAdapter(date)


class StaleResearch(StaleMilestone):
    """The research record changed after the revision the proposal was based on."""


def research_revision(research: ResearchArtifact) -> str:
    """Return a short digest of the authored fields, equal for equal records."""
    content = research.model_dump(mode="json", exclude_none=True)
    text = json.dumps(content, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _find(workspace: Path, research_id: str, source: Path) -> tuple[str, str, ResearchArtifact]:
    names = record_names(workspace, "research", source)
    matches = [n for n in names if n[:-3].split("-", 1)[0] == research_id]
    if len(matches) != 1 or not _SAFE_NAME.fullmatch(matches[0]):
        raise TaskFileError(source, "research", "research does not resolve to one file")
    name = matches[0]
    try:
        with open_directory(workspace) as root, open_directory(Path("research"), root) as fd:
            text = read_text(Path(name), 1, dir_fd=fd)
        record = load_frontmatter_model(
            Path("research") / name, ResearchArtifact, filename_prefix=True, text=text
        )
    except TaskFileError:
        raise TaskFileError(source, "research", "cannot load the research record") from None
    except (OSError, ValueError):
        raise TaskFileError(source, "research", "cannot read the research record") from None
    return name, text, record


def _require_plain_newlines(workspace: Path, name: str, source: Path) -> None:
    """Refuse a file whose raw bytes a patch cannot describe (CRLF or no final newline)."""
    try:
        with open_directory(workspace) as root, open_directory(Path("research"), root) as fd:
            raw = read_text(Path(name), 1, dir_fd=fd, normalize_newlines=False)
    except (OSError, ValueError):
        raise TaskFileError(source, "research", "cannot read the research record") from None
    if "\r" in raw or not raw.endswith("\n"):
        raise TaskFileError(
            source,
            "research",
            f"research/{name} needs LF line endings and a final newline "
            "before a patch can describe it; fix the file",
        )


def research_revision_of(workspace: Path, research_id: str) -> str:
    """Return the revision of one research record, for a proposal's `base`."""
    source = Path("research")
    if not _ID.fullmatch(research_id):
        raise TaskFileError(source, "id", "expected four ASCII digits")
    return research_revision(_find(workspace, research_id, source)[2])


def _date(path: Path, field: str, value: object) -> date:
    if not isinstance(value, str) or not _DATE.fullmatch(value):
        raise TaskFileError(path, field, "expected a date in YYYY-MM-DD format")
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise TaskFileError(path, field, "expected a real calendar date") from None


def _check_entry(path: Path, index: int, entry: dict) -> None:
    field = f"findings.{index}"
    text_value(path, f"{field}.id", entry["id"], prose=False)
    if entry["evidence"] not in get_args(Evidence):
        raise TaskFileError(path, f"{field}.evidence", "unsupported evidence class")
    if "kind" in entry and entry["kind"] not in get_args(SourceKind):
        raise TaskFileError(path, f"{field}.kind", "unsupported source kind")


def _review_finding(path: Path, index: int, entry: dict, raw: dict, sources: list[dict]) -> dict:
    """Return the finding as reviewed; refuse anything that would make it newly sourced."""
    field = f"findings.{index}"
    unverified = entry["evidence"] == "unverified"
    extra = "date" in entry or "kind" in entry
    url = raw.get("source")
    if url is None:
        if not unverified or extra:
            raise TaskFileError(
                path, field, "a finding without a source URL is unsourced and stays unverified"
            )
        return {**raw, "evidence": "unverified"}
    if unverified:
        if extra:
            raise TaskFileError(path, f"{field}.date", "a date needs a verified evidence class")
        return {**raw, "evidence": "unverified"}
    known = next((s for s in sources if s["url"] == url), None)
    given = _date(path, f"{field}.date", entry["date"]) if "date" in entry else None
    if known is not None and not raw.get("source_date_missing"):
        if given is not None:
            raise TaskFileError(path, f"{field}.date", "the source date is already recorded")
    elif known is None:
        if given is None:
            raise TaskFileError(path, f"{field}.date", "a person must supply the source date")
        source = {"url": url, "date": given, **({"kind": entry["kind"]} if "kind" in entry else {})}
        sources.append({**source, "evidence": entry["evidence"]})
    elif given is not None and given != _STORED_DATE.validate_python(known["date"]):
        raise TaskFileError(path, f"{field}.date", "differs from the recorded source date")
    elif given is None:
        raise TaskFileError(path, f"{field}.date", "a person must confirm the source date")
    return {k: v for k, v in raw.items() if k != "source_date_missing"} | {
        "evidence": entry["evidence"]
    }


def _apply(path: Path, meta: dict, data: dict) -> tuple[dict, list[dict]]:
    findings = [dict(f) for f in meta.get("findings", [])]
    sources = [dict(s) for s in meta.get("sources", [])]
    seen: set[str] = set()
    for index, entry in enumerate(data["findings"]):
        _check_entry(path, index, entry)
        if entry["id"] in seen:
            raise TaskFileError(path, f"findings.{index}.id", "duplicate finding")
        seen.add(entry["id"])
        spot = next((i for i, f in enumerate(findings) if f["id"] == entry["id"]), None)
        if spot is None:
            raise TaskFileError(path, f"findings.{index}.id", "finding does not exist")
        findings[spot] = _review_finding(path, index, entry, findings[spot], sources)
    return {"findings": findings, "sources": sources}, sources


def review_patch(path: Path, workspace: Path) -> str:
    """Return a patch that records the review, or raise without writing anything."""
    data = read_proposal(path, SCHEMA, _REQUIRED, set())
    if not isinstance(data["research"], str) or not _ID.fullmatch(data["research"]):
        raise TaskFileError(path, "research", "expected a four-digit research id")
    if not isinstance(data["base"], str) or not _BASE.fullmatch(data["base"]):
        raise TaskFileError(path, "base", "expected the 16-character revision")
    reviewer = text_value(path, "reviewer", data["reviewer"], prose=False)
    reviewed_on = _date(path, "reviewed_on", data["reviewed_on"])
    entries = object_list(path, "findings", data["findings"], _FINDING_KEYS, _FINDING_OPTIONAL)
    name, text, current = _find(workspace, data["research"], path)
    if research_revision(current) != data["base"]:
        raise StaleResearch(
            path,
            "base",
            "stale: the research record changed after the revision this proposal was based on; "
            "read the revision again and review the current record",
        )
    if current.status == "superseded":
        raise TaskFileError(path, "research", "a superseded record cannot be reviewed")
    _require_plain_newlines(workspace, name, path)
    meta, _body = split_frontmatter(text, path)
    changes, _ = _apply(path, meta, {**data, "findings": entries})
    changes = {**changes, "reviewed_by": reviewer, "reviewed_on": reviewed_on}
    try:
        ResearchArtifact.model_validate({**meta, **changes})
    except ValidationError:
        raise TaskFileError(path, "findings", "invalid value") from None
    if all(meta.get(k) == v for k, v in changes.items()):
        raise TaskFileError(path, "findings", "the proposal does not change the record")
    after = edit_frontmatter(text, path, changes)
    return edit_patch(f"research/{name}", text, after)
