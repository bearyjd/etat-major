"""Prepare the Decision a person made on a piece of advice, as a patch for Git review.

Nothing is written. Unlike `decision propose`, the patch carries a decided status, because
the file holds the person's own explicit answer, name and date. The advice stays labelled
`ai-generated`, a source an agent opened is never recorded as reviewed research, and the
research record is not touched. The person still applies or merges the patch.
"""

import re
from datetime import date, timedelta
from pathlib import Path

from pydantic import ValidationError

from etat_major.advice import AdviceSubject, StaleAdvice, advice_subject
from etat_major.advice_answer import SUPPORTING, check_advice
from etat_major.decision_proposal import _decision_id
from etat_major.proposal_input import new_file_patch, read_proposal, text_value
from etat_major.records import ADVISED_STATUS, Decision
from etat_major.taskfile import TaskFileError
from etat_major.workspace import load_workspace
from etat_major.yaml_text import dump_readable

SCHEMA = "etat-major/advice-decision@1"
_REQUIRED = {"schema", "feature", "base", "advice", "answer", "decided_name", "decided_on"}
_OTHER = {"postpone": "postponed", "reject": "rejected"}
_VERB = {"postponed": "Do not build this now", "rejected": "Do not build this"}
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def _status(path: Path, answer: object, recommendation: str) -> str:
    if answer == "agree":
        return ADVISED_STATUS[recommendation]
    if isinstance(answer, str) and answer in _OTHER:
        return _OTHER[answer]
    raise TaskFileError(path, "answer", "expected agree, postpone or reject")


def _date(path: Path, value: object) -> date:
    try:
        if isinstance(value, str) and _DATE.fullmatch(value):
            day = date.fromisoformat(value)
            # One day ahead, because the person may be in a later time zone than this host.
            if day <= date.today() + timedelta(days=1):
                return day
    except ValueError:
        pass
    raise TaskFileError(path, "decided_on", "expected a past or present date in YYYY-MM-DD format")


def _opened(path: Path, value: object, checks: list[dict], sourced: dict) -> set[str]:
    """Findings whose page the agent could not open and the person opened and confirmed."""
    unopened = {c["finding"] for c in checks if c["result"] == "could-not-open"}
    closed = {ref for ref in unopened if sourced[ref] != "none"}
    if not isinstance(value, list) or any(not isinstance(v, str) for v in value):
        raise TaskFileError(path, "opened", "expected a list of research references")
    if len(set(value)) != len(value) or not set(value) <= closed:
        raise TaskFileError(path, "opened", "only a source that could not be opened belongs here")
    return set(value)


def _recorded_checks(checks: list[dict], opened: set[str], day: date) -> list[dict]:
    rows = []
    for check in checks:
        person = check["finding"] in opened
        row = {
            "finding": check["finding"],
            "result": "supported" if person else check["result"],
            "checked_by": "person" if person else "ai",
        }
        # A copy, because YAML writes a repeated object as an alias instead of the date.
        row |= {"checked_on": day.replace()} if person else {}
        rows.append(row | ({"quote": check["quote"]} if check["quote"] else {}))
    return rows


def _choice(subject: AdviceSubject, advice: dict, status: str, note: str | None) -> dict:
    """What was decided. A person who overrules the advice does not get its reasons."""
    if status == ADVISED_STATUS[advice["recommendation"]]:
        reasons = {"chosen": advice["chosen"], "rationale": advice["rationale"]}
        alternatives = advice["alternatives"]
    else:
        reasons = {"chosen": f"{_VERB[status]}."}
        if note:
            reasons["rationale"] = note
        why = note or "The person decided against this advice and gave no reason."
        alternatives = [{"option": advice["chosen"], "why_not": why}]
    return {**reasons, "alternatives": alternatives}


def _load(path: Path, workspace: Path) -> tuple[dict, AdviceSubject, dict]:
    data = read_proposal(path, SCHEMA, _REQUIRED, {"opened", "note"})
    text_value(path, "feature", data["feature"], prose=False)
    subject = advice_subject(workspace, data["feature"])
    if data["base"] != subject.base:
        raise StaleAdvice(
            path, "base", "stale: the feature or its research changed; ask for new advice"
        )
    advice = check_advice(path, data["advice"], subject.expected)
    return data, subject, advice


def advice_decision_patch(path: Path, workspace: Path) -> str:
    """Return a patch that records the person's decision, or raise without writing anything."""
    data, subject, advice = _load(path, workspace)
    status = _status(path, data["answer"], advice["recommendation"])
    name = text_value(path, "decided_name", data["decided_name"], prose=False)
    note = text_value(path, "note", data["note"]) if "note" in data else None
    if note and status == ADVISED_STATUS[advice["recommendation"]]:
        raise TaskFileError(
            path, "note", "the decision follows the advice, so ask for a revision to change it"
        )
    opened = _opened(path, data.get("opened", []), advice["checks"], subject.expected)
    day = _date(path, data["decided_on"])
    checks = _recorded_checks(advice["checks"], opened, day)
    evidence = [c["finding"] for c in checks if c["result"] in SUPPORTING]
    if status == "approved" and not evidence:
        raise TaskFileError(
            path, "advice.checks", "no opened source supports this, so it cannot be approved"
        )
    record_id = _decision_id(path, workspace, load_workspace(workspace), None)
    extra = ("recommendation", "against", "changed", "would_change")
    record = {
        "id": record_id,
        "question": f"Should we build this: {subject.feature.title}?",
        "status": status,
        "decided_on": day,
        "decided_by": "human",
        "decided_name": name,
        **_choice(subject, advice, status, note),
        "evidence": evidence,
        "features": [subject.ref],
        "advice": {
            "provenance": "ai-generated",
            "followed": status == ADVISED_STATUS[advice["recommendation"]],
            **{key: advice[key] for key in extra},
            "checks": checks,
        },
    }
    try:
        Decision.model_validate(record)
    except ValidationError:
        raise TaskFileError(path, "record", "invalid decision") from None
    target = f"decisions/{record_id}-decision.md"
    return new_file_patch(target, f"---\n{dump_readable(record)}---\n")
