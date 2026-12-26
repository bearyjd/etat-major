"""Check the JSON an agent session returned as advice. Every field is untrusted text."""

from pathlib import Path
from typing import get_args

from etat_major.advice_sources import Access
from etat_major.proposal_input import object_list, text_value
from etat_major.records import ADVISED_STATUS, CheckResult, Recommendation
from etat_major.taskfile import TaskFileError

SCHEMA_ROUND = "etat-major/advice-round@1"
SUPPORTING = ("supported", "partly")
MAX_AGAINST = 5
_FIRST = {"recommendation", "chosen", "rationale", "alternatives", "checks"}
_FINAL = _FIRST | {"against", "changed", "would_change"}


def _checks(path: Path, value: object, expected: dict[str, Access]) -> list[dict]:
    if not expected and value == []:
        return []
    rows = object_list(path, "answer.checks", value, {"finding", "result", "quote"})
    checks = []
    for index, row in enumerate(rows):
        field = f"answer.checks.{index}"
        text_value(path, f"{field}.finding", row["finding"], prose=False)
        if row["result"] not in get_args(CheckResult):
            raise TaskFileError(path, f"{field}.result", "unsupported result")
        supports = row["result"] in SUPPORTING
        if supports or row["quote"] != "":
            text_value(path, f"{field}.quote", row["quote"])
        if supports and expected.get(row["finding"], "open") != "open":
            raise TaskFileError(
                path, field, "an agent cannot confirm this finding; the prompt says why"
            )
        if not supports and row["quote"] != "":
            raise TaskFileError(path, f"{field}.quote", "only a supporting check has a quote")
        checks.append({k: row[k] for k in ("finding", "result", "quote")})
    names = [row["finding"] for row in checks]
    if sorted(names) != sorted(expected):
        raise TaskFileError(path, "answer.checks", "expected one check for each cited finding")
    return checks


def _common(path: Path, value: object, keys: set[str], expected: dict[str, Access]) -> dict:
    if not isinstance(value, dict) or value.keys() != keys:
        raise TaskFileError(path, "answer", f"expected an object with {', '.join(sorted(keys))}")
    if value["recommendation"] not in get_args(Recommendation):
        raise TaskFileError(path, "answer.recommendation", "unsupported recommendation")
    rows = object_list(path, "answer.alternatives", value["alternatives"], {"option", "why_not"})
    return {
        "recommendation": value["recommendation"],
        "chosen": text_value(path, "answer.chosen", value["chosen"]),
        "rationale": text_value(path, "answer.rationale", value["rationale"]),
        "alternatives": [
            {k: text_value(path, f"answer.alternatives.{i}.{k}", row[k]) for k in sorted(row)}
            for i, row in enumerate(rows)
        ],
        "checks": _checks(path, value["checks"], expected),
    }


def check_recommendation(path: Path, value: object, expected: dict[str, Access]) -> dict:
    """Return the first-round answer, or raise naming the field."""
    return _common(path, value, _FIRST, expected)


def check_agreeable(path: Path, advice: dict, expected: dict[str, Access]) -> None:
    """Refuse advice to build that no person could agree to, because no source can back it."""
    if ADVISED_STATUS[advice["recommendation"]] != "approved":
        return
    for check in advice["checks"]:
        closed = check["result"] == "could-not-open" and expected[check["finding"]] != "none"
        if closed or check["result"] in SUPPORTING:
            return
    raise TaskFileError(
        path, "answer.recommendation", "no source can back this, so it cannot be approved"
    )


def check_advice(path: Path, value: object, expected: dict[str, Access]) -> dict:
    """Return the second-round answer, or raise naming the field."""
    answer = _common(path, value, _FINAL, expected)
    against = value["against"]
    if not isinstance(against, list) or not 1 <= len(against) <= MAX_AGAINST:
        raise TaskFileError(path, "answer.against", f"expected 1 to {MAX_AGAINST} objections")
    return {
        **answer,
        "against": [text_value(path, f"answer.against.{i}", t) for i, t in enumerate(against)],
        "changed": text_value(path, "answer.changed", value["changed"]),
        "would_change": text_value(path, "answer.would_change", value["would_change"]),
    }
