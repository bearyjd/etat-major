"""Prepare a Decision record from a person's own fields as a patch for Git review.

Nothing is written. The record is always `proposed`: the patch carries no `decided_by`,
`decided_on` or decided status, because only a person records a Decision, by editing the
file where they apply the patch. Every evidence link must resolve to a finding in a
research record whose sources a person has reviewed.
"""

import re
from pathlib import Path

from pydantic import ValidationError

from etat_major.proposal_input import (
    new_file_patch,
    next_free_id,
    object_list,
    read_proposal,
    record_names,
    text_value,
    used_ids,
)
from etat_major.records import Decision
from etat_major.refs import RefError, parse_ref
from etat_major.taskfile import TaskFileError
from etat_major.workspace import Workspace, load_workspace
from etat_major.yaml_text import dump_readable

SCHEMA = "etat-major/decision-proposal@1"
_REQUIRED = {"schema", "question", "chosen", "rationale", "alternatives", "evidence"}
_ID = re.compile(r"[0-9]{4}")


def _evidence(path: Path, ws: Workspace, value: object) -> list[str]:
    if not isinstance(value, list) or not 1 <= len(value) <= 20:
        raise TaskFileError(path, "evidence", "expected 1 to 20 research references")
    refs = []
    for index, item in enumerate(value):
        field = f"evidence.{index}"
        text_value(path, field, item, prose=False)
        try:
            ref = parse_ref(item)
        except RefError:
            raise TaskFileError(path, field, "expected a research reference") from None
        research = ws.get_research(ref.id) if ref.kind == "research" else None
        if research is None or (
            ref.fragment is not None and not any(f.id == ref.fragment for f in research.findings)
        ):
            raise TaskFileError(path, field, "research reference does not resolve")
        if research.status != "reviewed":
            raise TaskFileError(path, field, "only reviewed research can back a decision")
        refs.append(str(ref))
    if len(set(refs)) != len(refs):
        raise TaskFileError(path, "evidence", "duplicate reference")
    return refs


def _alternatives(path: Path, value: object) -> list[dict[str, str]]:
    rows = object_list(path, "alternatives", value, {"option", "why_not"})
    return [
        {
            key: text_value(path, f"alternatives.{i}.{key}", row[key])
            for key in ("option", "why_not")
        }
        for i, row in enumerate(rows)
    ]


def _decision_id(path: Path, workspace: Path, ws: Workspace, wanted: object) -> str:
    names = record_names(workspace, "decisions", path)
    taken = used_ids(names) | {d.id for d in ws.decisions}
    if wanted is None:
        return next_free_id([f"{i}.md" for i in taken])
    if not isinstance(wanted, str) or not _ID.fullmatch(wanted):
        raise TaskFileError(path, "id", "expected four ASCII digits")
    if wanted in taken:
        raise TaskFileError(path, "id", "a decision with this ID already exists")
    return wanted


def decision_patch(path: Path, workspace: Path) -> str:
    """Return a patch that creates the proposed decision, or raise without writing anything."""
    data = read_proposal(path, SCHEMA, _REQUIRED, {"id"})
    ws = load_workspace(workspace)
    fields = {
        name: text_value(path, name, data[name]) for name in ("question", "chosen", "rationale")
    }
    alternatives = _alternatives(path, data["alternatives"])
    evidence = _evidence(path, ws, data["evidence"])
    record_id = _decision_id(path, workspace, ws, data.get("id"))
    record = {
        "id": record_id,
        "question": fields["question"],
        "status": "proposed",
        "chosen": fields["chosen"],
        "rationale": fields["rationale"],
        "alternatives": alternatives,
        "evidence": evidence,
    }
    try:
        Decision.model_validate(record)
    except ValidationError:
        raise TaskFileError(path, "record", "invalid decision") from None
    return new_file_patch(
        f"decisions/{record_id}-decision.md", f"---\n{dump_readable(record)}---\n"
    )
