"""Serialization for the versioned CLI contracts."""

import json
import sys
from dataclasses import fields, is_dataclass

from etat_major.code_trace import CodeTrace, FeatureReason
from etat_major.consequences import Consequences, FeatureLine
from etat_major.records import Decision, Feature
from etat_major.refs import Ref
from etat_major.taskfile import TaskFileError
from etat_major.text_safety import public_source_url, public_text, safe
from etat_major.trace import ARCHITECTURE_PROBLEM_STATES, ArchLine, Trace
from etat_major.workspace import Issue, feature_ref

COMMAND_NAMES = {
    "trace": "trace",
    "decisions": "decisions-list",
    "index": "index",
    "progress": "progress",
    "workspace": "workspace-validate",
    "gradle-deps": "gradle-deps",
    "gradle-drift": "gradle-drift",
    "components-validate": "components-validate",
    "components-map": "components-map",
    "components-coverage": "components-coverage",
    "components-seed": "components-seed",
    "milestone": "milestone-closeout",
}


def json_format_requested(argv: list[str]) -> bool:
    formats = []
    for index, arg in enumerate(argv):
        if arg == "--":
            break
        if arg.startswith("--format="):
            formats.append(arg.partition("=")[2])
        elif arg == "--format" and index + 1 < len(argv):
            formats.append(argv[index + 1])
    return bool(formats and formats[-1] == "json")


def issue_data(issue: Issue, severity: str | None = None) -> dict[str, str]:
    return {
        "path": public_text(issue.path),
        "field": public_text(issue.field or "file"),
        "message": public_text(issue.message),
        "severity": issue.severity if severity is None else severity,
    }


def json_result(
    command: str,
    status: int,
    data: dict[str, object] | None = None,
    *,
    issues: tuple[Issue, ...] = (),
    warnings: tuple[Issue, ...] = (),
) -> int:
    envelope = {
        "schema": f"etat-major/{COMMAND_NAMES[command]}@1",
        "ok": status == 0,
        "data": data,
        "issues": [issue_data(issue) for issue in issues]
        + [issue_data(warning, "warning") for warning in warnings],
    }
    sys.stdout.write(json.dumps(envelope, sort_keys=True, ensure_ascii=True, indent=2) + "\n")
    return status


def json_error(command: str, error: TaskFileError) -> int:
    issue = Issue(error.filename, error.field_name, error.message)
    if command in {"gradle-deps", "gradle-drift"} or command.startswith("components-"):
        issue = Issue(safe(error.filename), safe(error.field_name), safe(error.message))
    return json_result(command, 2, issues=(issue,))


def _trace_value(value: object) -> object:
    if isinstance(value, Ref):
        return public_text(str(value))
    if isinstance(value, tuple):
        return [_trace_value(item) for item in value]
    if is_dataclass(value) and not isinstance(value, type):
        return {
            item.name: (
                public_source_url(getattr(value, item.name))
                if item.name == "source"
                else _trace_value(getattr(value, item.name))
            )
            for item in fields(value)
        }
    return public_text(value) if isinstance(value, str) else value


def _trace_architecture(row: ArchLine) -> dict[str, object]:
    data: dict[str, object] = {
        "ref": public_text(str(row.ref)),
        "relation": row.relation,
        "state": row.state,
        "provenance": row.provenance,
    }
    if row.paths is not None:
        data["paths"] = [safe(path) for path in row.paths]
        data["ancestors"] = list(row.ancestors)
    return data


def _feature_summary(feature: Feature) -> dict[str, object]:
    return {
        "ref": str(feature_ref(feature)),
        "title": public_text(feature.title),
        "status": feature.status,
        "provenance": "human",
    }


def trace_data(trace: Trace, omitted_issues: int) -> dict[str, object]:
    feature = trace.feature
    return {
        "feature": _feature_summary(feature)
        | {"outcome": None if feature.outcome is None else public_text(feature.outcome)},
        "research": _trace_value(trace.research),
        "decisions": _trace_value(trace.decisions),
        "architecture": [_trace_architecture(row) for row in trace.architecture],
        "acceptance": _trace_value(trace.acceptance),
        "links": _trace_value(trace.links),
        "omitted_issues": omitted_issues,
    }


def trace_issues(trace: Trace) -> tuple[Issue, ...]:
    return tuple(
        Issue(str(feature_ref(trace.feature)), "architecture", f"{row.state}: {row.ref}")
        for row in trace.architecture
        if row.state in ARCHITECTURE_PROBLEM_STATES
    )


def _feature_reason(row: FeatureReason) -> dict[str, object]:
    return _feature_summary(row.trace.feature) | {
        "matches": _trace_value(row.matches),
        "decisions": _trace_value(row.trace.decisions),
        "research": _trace_value(row.trace.research),
    }


def code_trace_data(code: CodeTrace, omitted_issues: int) -> dict[str, object]:
    return {
        "code": {
            "ref": public_text(str(code.ref)),
            "state": code.state,
            "component_matches": code.component_matches,
            "owners": _trace_value(code.owners),
            "ties": _trace_value(code.ties),
        },
        "result": "referenced" if code.features else "unreferenced",
        "features": [_feature_reason(row) for row in code.features],
        "omitted_issues": omitted_issues,
    }


def code_trace_issues(code: CodeTrace) -> tuple[Issue, ...]:
    missing = Issue(str(code.ref), "ref", "missing: not found in the supplied input")
    return ((missing,) if code.state == "missing" else ()) + tuple(
        Issue(str(feature_ref(row.trace.feature)), "architecture", f"{match.state}: {match.ref}")
        for row in code.features
        for match in row.matches
        if match.state in ARCHITECTURE_PROBLEM_STATES
    )


def decisions_data(decisions: list[Decision], omitted_issues: int) -> dict[str, object]:
    return {
        "decisions": [
            {
                "ref": f"decision:{decision.id}",
                "status": decision.status,
                "decided_by": decision.decided_by,
                "question": public_text(decision.question),
            }
            for decision in decisions
        ],
        "omitted_issues": omitted_issues,
    }


def _consequence_feature(row: FeatureLine) -> dict[str, object]:
    return {
        "ref": public_text(str(row.ref)),
        "found": row.found,
        "status": row.status,
        "provenance": row.provenance,
        "title": public_text(row.title),
        "reached_by": _trace_value(row.reached_by),
        "outcome": _trace_value(row.outcome),
        "architecture": [_trace_architecture(link) for link in row.architecture],
        "tasks": _trace_value(row.tasks),
    }


def consequences_data(found: Consequences, omitted_issues: int) -> dict[str, object]:
    return {
        "subject": public_text(str(found.subject)),
        "research": _trace_value(found.research),
        "decisions": _trace_value(found.decisions),
        "features": [_consequence_feature(row) for row in found.features],
        "omitted_issues": omitted_issues,
    }


def consequences_issues(found: Consequences) -> tuple[Issue, ...]:
    return tuple(
        Issue(str(row.ref), "architecture", f"{link.state}: {link.ref}")
        for row in found.features
        for link in row.architecture
        if link.state in ARCHITECTURE_PROBLEM_STATES
    )
