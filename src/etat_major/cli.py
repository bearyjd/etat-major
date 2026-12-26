"""``etat-major`` command line. All commands operate locally.

Exit codes: 0 ok; 1 the trace has missing/stale/gap items or the workspace has validation
errors; 2 usage errors (bad arguments, unreadable workspace or graph file).
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from etat_major import __version__
from etat_major.acceptance_tests import supplied_revision
from etat_major.advice_cli import advice_parser, run_advice
from etat_major.cli_json import (
    COMMAND_NAMES,
    decisions_data,
    json_error,
    json_format_requested,
    json_result,
)
from etat_major.closeout_cli import closeout_parser, run_closeout
from etat_major.components_cli import components_parser, run_components
from etat_major.decision_proposal import decision_patch
from etat_major.evidence import ArchitectureIndexes, load_progress
from etat_major.evidence_render import progress_data, render_text
from etat_major.export_cli import export_parser, run_export
from etat_major.floorplan import load_graph
from etat_major.floorplan_runner import floorplan_parser, run_floorplan_cli
from etat_major.gradle_cli import run_gradle
from etat_major.milestone_proposal import StaleMilestone, milestone_patch
from etat_major.plan_cli import plan_parser, run_plan
from etat_major.record_proposal import record_patch
from etat_major.repo_index import load_repo_index
from etat_major.request_cli import add_request_arguments, run_requests
from etat_major.research_brief import BRIEF_TYPES, write_brief
from etat_major.research_import import import_answer, preview_import
from etat_major.research_review import StaleResearch, research_revision_of, review_patch
from etat_major.roadmap_preview import roadmap_preview
from etat_major.task_cli import run_task, task_parser
from etat_major.taskfile import TaskFileError
from etat_major.text_safety import public_text, safe
from etat_major.trace_cli import (
    component_inputs,
    escaped_component_issues,
    parse_trace_ref,
    trace_parser,
    trace_report,
)
from etat_major.trail import load_wiring
from etat_major.web import run_serve, serve_parser
from etat_major.workspace import Issue, load_workspace

OK, PROBLEMS, USAGE = 0, 1, 2
_ISSUE_PATH_LIMIT = 256
_INVALID_LINE_LIMIT = 512


EXIT_CODES = (
    "Exit codes\n"
    "0 success, including warnings and unsourced findings\n"
    "1 missing, stale or gap trace items, or workspace validation issues\n"
    "2 usage errors, including unknown features and invalid workspaces or graphs"
)


class _ArgumentError(ValueError):
    def __init__(self, parser: _ArgumentParser, message: str) -> None:
        super().__init__(message)
        self.parser = parser


class _ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise _ArgumentError(self, message)

    def text_error(self, message: str) -> None:
        detail = public_text(message)
        detail = detail if len(detail) <= 80 else detail[:80] + "…"
        super().error(safe(detail))


def _parser() -> argparse.ArgumentParser:
    help_options = {"epilog": EXIT_CODES, "formatter_class": argparse.RawDescriptionHelpFormatter}
    parser = _ArgumentParser(prog="etat-major", **help_options)
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)
    trace = sub.add_parser(
        "trace",
        help="trace a feature to its code, code to its features, or a record to what it led to",
        **help_options,
    )
    trace_parser(trace)
    index = sub.add_parser(
        "index", help="export an architecture and symbol snapshot", **help_options
    )
    index.add_argument("--graph", type=Path, required=True, help="Floorplan graph.json")
    index.add_argument("--trail", type=Path, required=True, help="Trail wiring.json")
    index.add_argument("--revision", help="caller-supplied Git commit SHA for both artifacts")
    index.add_argument("--indexed-at", help="caller-supplied RFC 3339 index timestamp")
    decisions = sub.add_parser("decisions", help="decision records")
    dsub = decisions.add_subparsers(dest="action", required=True)
    dlist = dsub.add_parser(
        "list", help="list all decisions, rejected and postponed included", **help_options
    )
    dlist.add_argument("--workspace", type=Path, required=True)
    _decision_parser(sub.add_parser("decision", help="propose a new decision record"))
    advice_parser(sub.add_parser("advice", help="prepare advice on a feature and its decision"))
    _research_parser(sub.add_parser("research", help="prepare and import manual research"))
    _milestone_parser(
        sub.add_parser("milestone", help="close out or propose a change to a milestone")
    )
    _record_parser(sub.add_parser("record", help="propose a change to an existing task or feature"))
    task_parser(sub.add_parser("task", help="prepare one task's context for a person to copy"))
    plan_parser(sub.add_parser("plan", help="propose records from a Spec Kit or OpenSpec folder"))
    _gradle_parser(sub.add_parser("gradle", help="inspect recorded Gradle dependencies"))
    components_parser(sub.add_parser("components", help="inspect and seed component models"))
    floorplan_parser(sub.add_parser("floorplan", help="run a pinned deterministic Floorplan step"))
    progress = sub.add_parser("progress", help="derive progress from local Git and recorded PRs")
    _progress_parser(progress)
    workspace = sub.add_parser("workspace", help="inspect an intent workspace")
    validate = workspace.add_subparsers(dest="action", required=True).add_parser(
        "validate", help="report workspace validation issues", **help_options
    )
    validate.add_argument("--workspace", type=Path, required=True)
    serve_parser(sub.add_parser("serve", help="serve one read-only Planning view on loopback"))
    export_parser(sub.add_parser("export", help="print a read-only view as JSON or HTML"))
    for command in (trace, index, dlist, progress, validate):
        command.add_argument("--format", choices=("json", "text"), default="text")
    return parser


def _progress_parser(progress: argparse.ArgumentParser) -> None:
    for flag in ("workspace", "repo", "prs", "releases"):
        progress.add_argument(f"--{flag}", type=Path, required=True)
    progress.add_argument("--graph", type=Path, help="optional recorded Floorplan graph")
    progress.add_argument("--trail", type=Path, help="optional recorded Trail wiring")
    progress.add_argument("--meute", type=Path, help="optional recorded Meute snapshot")
    progress.add_argument("--junit", type=Path, help="optional JUnit XML naming acceptance items")
    progress.add_argument("--junit-revision", help="full commit SHA the --junit file was run at")
    progress.add_argument("--as-of", help="date for overdue milestone checks (YYYY-MM-DD)")


def _research_parser(parser: argparse.ArgumentParser) -> None:
    actions = parser.add_subparsers(dest="action", required=True)
    brief = actions.add_parser("brief", help="write a research prompt for a feature or project")
    brief.add_argument("ref", help="feature:<project>/<id> or project:<project>")
    brief.add_argument("--workspace", type=Path, required=True)
    brief.add_argument("--out", type=Path, required=True)
    brief.add_argument(
        "--type",
        choices=BRIEF_TYPES,
        help="project brief to write: competitor (default), comparison or market",
    )
    paste = actions.add_parser("import", help="save a pasted answer as an unreviewed artifact")
    paste.add_argument("file", type=Path)
    paste.add_argument("--workspace", type=Path, required=True)
    paste.add_argument("--id", help="four-digit research ID (required unless --preview)")
    paste.add_argument(
        "--preview",
        action="store_true",
        help="print the patch the import would create and write nothing",
    )
    add_request_arguments(paste, actions)
    _review_parser(actions.add_parser("review", help="prepare a source review as a patch"))
    preview = actions.add_parser(
        "roadmap-preview", help="validate a proposed roadmap and print a patch"
    )
    preview.add_argument("file", type=Path)
    preview.add_argument("--project", required=True)
    preview.add_argument("--workspace", type=Path, required=True)


def _review_parser(parser: argparse.ArgumentParser) -> None:
    actions = parser.add_subparsers(dest="review_action", required=True)
    propose = actions.add_parser(
        "propose", help="validate a source-review proposal and print a patch; nothing is written"
    )
    propose.add_argument("file", type=Path)
    propose.add_argument("--workspace", type=Path, required=True)
    revision = actions.add_parser("revision", help="print a research record's revision")
    revision.add_argument("id", help="four-digit research ID")
    revision.add_argument("--workspace", type=Path, required=True)


def _decision_parser(parser: argparse.ArgumentParser) -> None:
    propose = parser.add_subparsers(dest="action", required=True).add_parser(
        "propose", help="validate a decision proposal and print a patch; nothing is written"
    )
    propose.add_argument("file", type=Path)
    propose.add_argument("--workspace", type=Path, required=True)


def _milestone_parser(parser: argparse.ArgumentParser) -> None:
    actions = parser.add_subparsers(dest="action", required=True)
    propose = actions.add_parser(
        "propose", help="validate a milestone proposal and print a patch; nothing is written"
    )
    propose.add_argument("file", type=Path)
    propose.add_argument("--project", required=True)
    propose.add_argument("--workspace", type=Path, required=True)
    closeout_parser(
        actions.add_parser(
            "closeout",
            help="compare approved wording with the records now; nothing is written",
        )
    )


def _record_parser(parser: argparse.ArgumentParser) -> None:
    actions = parser.add_subparsers(dest="action", required=True)
    propose = actions.add_parser(
        "propose", help="validate a task or feature proposal and print a patch; nothing is written"
    )
    propose.add_argument("file", type=Path)
    propose.add_argument("--project", required=True)
    propose.add_argument("--workspace", type=Path, required=True)


def _gradle_parser(parser: argparse.ArgumentParser) -> None:
    actions = parser.add_subparsers(dest="action", required=True)
    deps = actions.add_parser("deps", help="read declared project dependencies")
    drift = actions.add_parser("drift", help="compare declarations with recorded code evidence")
    drift.add_argument("--graph", type=Path, required=True)
    drift.add_argument("--trail", type=Path)
    drift.add_argument("--verbose", action="store_true", help="show Trail-only pair details")
    for action in (deps, drift):
        action.add_argument("--root", type=Path, required=True)
        action.add_argument("--format", choices=("json", "text"), default="text")


def _err(message: str) -> None:
    print(f"error: {safe(public_text(message))}", file=sys.stderr)


def _print_issues(issues: tuple[Issue, ...], omitted: int, *, generic: bool = False) -> None:
    for issue in issues:
        path = safe(public_text(issue.path), limit=_ISSUE_PATH_LIMIT)
        field = issue.field or "file"
        message = "invalid workspace record" if generic else public_text(issue.message)
        line = f"invalid: {path}: field '{field}': {message}"
        print(safe(line, limit=_INVALID_LINE_LIMIT), file=sys.stderr)
    if omitted:
        print(f"... {omitted} more issues", file=sys.stderr)


def _print_warnings(warnings: tuple[Issue, ...]) -> None:
    for warning in warnings:
        print(f"warning: {safe(public_text(str(warning)))}", file=sys.stderr)


def _load_indexes(args: argparse.Namespace) -> ArchitectureIndexes:
    return ArchitectureIndexes(
        load_graph(args.graph) if args.graph is not None else None,
        load_wiring(args.trail) if args.trail is not None else None,
    )


def _trace(args: argparse.Namespace) -> int:
    ref = parse_trace_ref(args.ref)
    indexes = _load_indexes(args)
    ws = load_workspace(args.workspace)
    components, component_issues = component_inputs(args.components)
    if args.format == "json":
        component_issues = escaped_component_issues(component_issues)
    if any(issue.severity == "error" for issue in component_issues):
        if args.format == "json":
            return json_result(args.command, USAGE, issues=component_issues)
        _print_issues(component_issues, 0)
        return USAGE
    report = trace_report(ws, ref, indexes, components)
    status = PROBLEMS if report.has_problems or ws.issues else OK
    if args.format == "json":
        issues = ws.issues + report.issues + component_issues
        return json_result(
            args.command, status, report.data, issues=issues, warnings=report.warnings
        )
    _print_issues(ws.issues, ws.omitted_issues)
    _print_warnings(component_issues)
    sys.stdout.write(report.text)
    return status


def _decisions_list(args: argparse.Namespace) -> int:
    ws = load_workspace(args.workspace)
    decisions = sorted(ws.decisions, key=lambda decision: decision.id)
    status = PROBLEMS if ws.issues else OK
    if args.format == "json":
        return json_result(
            args.command,
            status,
            decisions_data(decisions, ws.omitted_issues),
            issues=ws.issues,
            warnings=ws.warnings,
        )
    _print_issues(ws.issues, ws.omitted_issues)
    _print_warnings(ws.warnings)
    for decision in decisions:
        by = decision.decided_by or "none"
        question = public_text(decision.question)
        print(safe(f"decision:{decision.id}  {decision.status}  {by}  {question}"))
    return status


def _workspace_validate(args: argparse.Namespace) -> int:
    ws = load_workspace(args.workspace, validate_all=True)
    status = PROBLEMS if ws.issues else OK
    if args.format == "json":
        return json_result(args.command, status, {}, issues=ws.issues, warnings=ws.warnings)
    _print_issues(ws.issues, ws.omitted_issues)
    _print_warnings(ws.warnings)
    if status == OK:
        print("ok")
    return status


def _index(args: argparse.Namespace) -> int:
    index = load_repo_index(
        args.graph, args.trail, revision=args.revision, indexed_at=args.indexed_at
    )
    if args.format == "json":
        return json_result(args.command, OK, index.to_data())
    sys.stdout.write(index.to_text())
    return OK


def _closeout(args: argparse.Namespace) -> int:
    try:
        report = run_closeout(args)
    except StaleMilestone as exc:
        _err(str(exc))
        return PROBLEMS
    if args.format == "json":
        return json_result(args.command, report.status, report.data, issues=report.issues)
    _print_issues(report.issues, report.omitted_issues, generic=True)
    sys.stdout.write(report.text)
    return report.status


def _milestone(args: argparse.Namespace) -> int:
    if args.action == "closeout":
        return _closeout(args)
    try:
        sys.stdout.write(milestone_patch(args.file, args.workspace, args.project))
    except StaleMilestone as exc:
        _err(str(exc))
        return PROBLEMS
    except TaskFileError as exc:
        _err(str(exc))
        return USAGE
    return OK


def _decision(args: argparse.Namespace) -> int:
    try:
        sys.stdout.write(decision_patch(args.file, args.workspace))
    except TaskFileError as exc:
        _err(str(exc))
        return USAGE
    return OK


def _record(args: argparse.Namespace) -> int:
    try:
        sys.stdout.write(record_patch(args.file, args.workspace, args.project))
    except StaleMilestone as exc:
        _err(str(exc))
        return PROBLEMS
    except TaskFileError as exc:
        _err(str(exc))
        return USAGE
    return OK


def _review(args: argparse.Namespace) -> int:
    if args.review_action == "revision":
        print(research_revision_of(args.workspace, args.id))
        return OK
    try:
        sys.stdout.write(review_patch(args.file, args.workspace))
    except StaleResearch as exc:
        _err(str(exc))
        return PROBLEMS
    return OK


def _research(args: argparse.Namespace) -> int:
    try:
        if args.action == "brief":
            write_brief(args.ref, args.workspace, args.out, args.type)
        elif args.action == "review":
            return _review(args)
        elif args.action == "requests" or getattr(args, "requests", False):
            run_requests(args)
        elif args.action == "roadmap-preview":
            sys.stdout.write(roadmap_preview(args.file, args.workspace, args.project))
        elif args.preview:
            sys.stdout.write(preview_import(args.file, args.workspace, args.id))
        elif args.id is None:
            raise TaskFileError(args.file, "id", "--id is required unless --preview is given")
        else:
            import_answer(args.file, args.workspace, args.id)
    except TaskFileError as exc:
        _err(str(exc))
        return USAGE
    return OK


def _as_of(value: str | None) -> date | None:
    if value is None:
        return None
    try:
        parsed = date.fromisoformat(value)
        if parsed.isoformat() == value:
            return parsed
    except ValueError:
        pass
    raise TaskFileError(Path("progress"), "as-of", "expected a YYYY-MM-DD date")


def _progress(args: argparse.Namespace) -> int:
    as_of = _as_of(args.as_of)
    revision = supplied_revision("progress", args.junit, args.junit_revision)
    report = load_progress(
        args.workspace,
        args.repo,
        args.prs,
        args.releases,
        indexes=_load_indexes(args),
        today=as_of,
        use_clock=args.format != "json",
        meute=args.meute,
        junit=args.junit,
        junit_revision=revision,
    )
    status = PROBLEMS if report.issues else OK
    if args.format == "json":
        data = progress_data(report) | {
            "as_of": args.as_of,
            "omitted_issues": report.omitted_issues,
        }
        return json_result(args.command, status, data, issues=report.issues)
    _print_issues(report.issues, report.omitted_issues, generic=True)
    sys.stdout.write(render_text(report))
    return status


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    try:
        args = _parser().parse_args(argv)
    except _ArgumentError as exc:
        command = _result_command(argv)
        if command in COMMAND_NAMES and json_format_requested(argv):
            issue = Issue(COMMAND_NAMES[command], "arguments", "invalid command arguments")
            return json_result(command, USAGE, issues=(issue,))
        exc.parser.text_error(str(exc))
        return USAGE
    handlers = {
        "trace": _trace,
        "decisions": _decisions_list,
        "index": _index,
        "decision": _decision,
        "advice": run_advice,
        "research": _research,
        "milestone": _milestone,
        "record": _record,
        "task": run_task,
        "plan": run_plan,
        "progress": _progress,
        "workspace": _workspace_validate,
        "gradle": run_gradle,
        "components": run_components,
        "floorplan": run_floorplan_cli,
        "serve": run_serve,
        "export": run_export,
    }
    try:
        return handlers[args.command](args)
    except TaskFileError as exc:
        if getattr(args, "format", None) == "json":
            return json_error(_result_command(argv), exc)
        _err(str(exc))
        return USAGE


def _result_command(argv: list[str]) -> str:
    if not argv:
        return ""
    if argv[0] == "gradle":
        return "gradle-drift" if argv[1:2] == ["drift"] else "gradle-deps"
    if argv[0] == "components":
        action = argv[1] if len(argv) > 1 else ""
        return (
            f"components-{action}"
            if action in ("map", "coverage", "seed")
            else "components-validate"
        )
    if argv[0] == "milestone" and argv[1:2] != ["closeout"]:
        return ""
    return argv[0]


if __name__ == "__main__":
    sys.exit(main())
