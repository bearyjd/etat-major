"""Arguments, component inputs and report assembly for ``etat-major trace``."""

from __future__ import annotations

import argparse
from collections.abc import Mapping
from dataclasses import dataclass, replace
from pathlib import Path

from etat_major.cli_json import (
    code_trace_data,
    code_trace_issues,
    consequences_data,
    consequences_issues,
    trace_data,
    trace_issues,
)
from etat_major.code_trace import CODE_KINDS, trace_code
from etat_major.components import ComponentModel, load_component_directory, load_components
from etat_major.consequences import RECORD_KINDS, trace_consequences
from etat_major.evidence import ArchitectureIndexes
from etat_major.refs import Ref, RefError, parse_ref
from etat_major.render import render_code_trace, render_consequences, render_trace
from etat_major.taskfile import TaskFileError
from etat_major.text_safety import safe
from etat_major.trace import TraceError, trace_feature
from etat_major.workspace import Issue, Workspace, feature_ref

_FORMS = (
    "feature:<project>/<id>, component:<project>/<id>, fp:f:<path>, trail:<path>#<symbol>, "
    "research:<id> or decision:<id>"
)


@dataclass(frozen=True)
class TraceReport:
    has_problems: bool
    text: str
    data: dict[str, object]
    issues: tuple[Issue, ...]
    warnings: tuple[Issue, ...]


def trace_parser(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("ref", help=_FORMS)
    parser.add_argument("--workspace", type=Path, required=True, help="intent workspace directory")
    parser.add_argument("--graph", type=Path, help="Floorplan graph.json (floorplan/graph@1)")
    parser.add_argument("--trail", type=Path, help="Trail wiring.json (version 1)")
    parser.add_argument("--components", type=Path, help="component model file or directory")


def parse_trace_ref(text: str) -> Ref:
    try:
        ref = parse_ref(text)
    except RefError as exc:
        raise TaskFileError(Path("trace"), "ref", str(exc)) from None
    if ref.kind not in {"feature", *CODE_KINDS, *RECORD_KINDS}:
        raise TaskFileError(Path("trace"), "ref", f"expected {_FORMS}")
    if ref.kind == "research" and ref.fragment is not None:
        message = "expected a whole research record, without '#<finding>'"
        raise TaskFileError(Path("trace"), "ref", message)
    return ref


def component_inputs(
    path: Path | None,
) -> tuple[dict[str, ComponentModel] | None, tuple[Issue, ...]]:
    if path is None:
        return None, ()
    try:
        return load_component_directory(path)
    except NotADirectoryError:
        model, issues = load_components(path)
        return {model.project: model} if model else {}, issues
    except (OSError, ValueError):
        return {}, (Issue(path.name or "components", "file", "cannot open component source"),)


def escaped_component_issues(issues: tuple[Issue, ...]) -> tuple[Issue, ...]:
    return tuple(
        replace(
            issue,
            path=safe(issue.path),
            field=safe(issue.field or "file"),
            message=safe(issue.message),
        )
        for issue in issues
    )


def _feature_report(
    ws: Workspace,
    ref: Ref,
    indexes: ArchitectureIndexes,
    components: Mapping[str, ComponentModel] | None,
) -> TraceReport:
    trace = trace_feature(ws, indexes.graph, ref, trail=indexes.trail, components=components)
    return TraceReport(
        trace.has_problems,
        render_trace(trace),
        trace_data(trace, ws.omitted_issues),
        trace_issues(trace),
        tuple(Issue(str(ref), "evidence", message) for message in trace.warnings),
    )


def _code_report(
    ws: Workspace,
    ref: Ref,
    indexes: ArchitectureIndexes,
    components: Mapping[str, ComponentModel] | None,
) -> TraceReport:
    code = trace_code(ws, ref, graph=indexes.graph, trail=indexes.trail, components=components)
    return TraceReport(
        code.has_problems,
        render_code_trace(code),
        code_trace_data(code, ws.omitted_issues),
        code_trace_issues(code),
        tuple(
            Issue(str(feature_ref(row.trace.feature)), "evidence", message)
            for row in code.features
            for message in row.trace.warnings
        ),
    )


def _record_report(
    ws: Workspace,
    ref: Ref,
    indexes: ArchitectureIndexes,
    components: Mapping[str, ComponentModel] | None,
) -> TraceReport:
    found = trace_consequences(ws, indexes.graph, ref, trail=indexes.trail, components=components)
    return TraceReport(
        found.has_problems,
        render_consequences(found),
        consequences_data(found, ws.omitted_issues),
        consequences_issues(found),
        tuple(Issue(str(ref), "evidence", message) for message in found.warnings),
    )


def trace_report(
    ws: Workspace,
    ref: Ref,
    indexes: ArchitectureIndexes,
    components: Mapping[str, ComponentModel] | None,
) -> TraceReport:
    build = _feature_report
    if ref.kind in CODE_KINDS:
        build = _code_report
    elif ref.kind in RECORD_KINDS:
        build = _record_report
    try:
        return build(ws, ref, indexes, components)
    except TraceError as exc:
        raise TaskFileError(Path("trace"), "ref", str(exc)) from None
