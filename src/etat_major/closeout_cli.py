"""Arguments, inputs and output of ``etat-major milestone closeout``."""

from __future__ import annotations

from argparse import ArgumentParser, Namespace
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from etat_major.acceptance_tests import match_tests, supplied_revision
from etat_major.closeout import UNREADABLE_NOW, Closeout, Line, RecordCloseout, compare
from etat_major.closeout_history import load_history
from etat_major.closeout_wording import starting_proposals, wording_patch
from etat_major.evidence import ArchitectureIndexes, ProgressReport, derive_progress
from etat_major.evidence_git import EMPTY_GIT_EVIDENCE, load_git
from etat_major.evidence_records import load_prs, load_releases
from etat_major.junit_xml import JUnitReport, load_junit
from etat_major.planning import Milestone
from etat_major.refs import Ref
from etat_major.taskfile import TaskFileError
from etat_major.text_safety import safe
from etat_major.workspace import Issue, Workspace, load_workspace

_COMMAND = Path("milestone")
_EVIDENCE = ("repo", "prs", "releases")
_WORDINGS = {"no-approved-version": "not compared"}
_SCOPES = {
    "planned": "in the approved plan",
    "left": "not in the approved plan or in the milestone now",
}
_UNKNOWN_SCOPE = (
    "not known whether it was in the approved plan: its file in that commit could not be read"
)
NOT_RECORDED = (
    "closeout  not recorded: no record says whether a milestone was closed out. "
    "Skipping it is allowed and blocks nothing."
)
_FOOTER = (
    NOT_RECORDED,
    "Closing the milestone, accepting work and deferring it stay a person's step.",
    "To change wording: edit one of the `proposals` that --format json prints, save it, and run "
    "this command again with --wording FILE to print the patch.",
)


@dataclass(frozen=True)
class CloseoutReport:
    status: int
    text: str
    data: dict[str, object] | None = None
    issues: tuple[Issue, ...] = ()
    omitted_issues: int = 0


def closeout_parser(parser: ArgumentParser) -> None:
    parser.add_argument("id", help="milestone ID inside the project, such as m3")
    parser.add_argument("--project", required=True)
    parser.add_argument("--workspace", type=Path, required=True)
    for flag, description in (
        ("repo", "local repository for Git evidence; needs --prs and --releases"),
        ("prs", "recorded pull request JSON"),
        ("releases", "recorded release JSON"),
        ("junit", "optional JUnit XML naming acceptance items"),
    ):
        parser.add_argument(f"--{flag}", type=Path, help=description)
    parser.add_argument("--junit-revision", help="full commit SHA the --junit file was run at")
    parser.add_argument(
        "--wording",
        type=Path,
        action="append",
        metavar="FILE",
        help="proposal with new wording; prints only the patch. Repeat it for more records",
    )
    parser.add_argument("--format", choices=("json", "text"), default="text")


def _milestone(ws: Workspace, project: str, id_: str) -> Milestone:
    found = [m for owner, m in ws.milestones if (owner, m.id) == (project, id_)]
    if len(found) != 1:
        message = "does not resolve to one valid record; run etat-major workspace validate"
        raise TaskFileError(_COMMAND, "milestone", message)
    return found[0]


def _evidence(
    args: Namespace, ws: Workspace
) -> tuple[ProgressReport, JUnitReport | None, str | None]:
    """Derive progress once from one read of the workspace. Without inputs, nothing is proven."""
    given = [getattr(args, name) is not None for name in _EVIDENCE]
    if any(given) != all(given):
        message = "expected --repo, --prs and --releases together"
        raise TaskFileError(_COMMAND, "evidence", message)
    revision = supplied_revision("milestone", args.junit, args.junit_revision)
    git, prs = EMPTY_GIT_EVIDENCE, ()
    if args.repo is not None:
        prs = load_prs(args.prs)
        known = frozenset(f"{task.project}/{task.id}" for task in ws.tasks)
        git = load_git(args.repo, prs, load_releases(args.releases), known)
    report = derive_progress(ws, git, prs, (), None, ArchitectureIndexes())
    tests = load_junit(args.junit, revision=revision) if args.junit is not None else None
    return report, tests, git.head


def run_closeout(args: Namespace) -> CloseoutReport:
    ws = load_workspace(args.workspace)
    milestone = _milestone(ws, args.project, args.id)
    if args.wording:
        if args.format == "json":
            raise TaskFileError(_COMMAND, "wording", "prints a patch, not JSON")
        patch = wording_patch(args.wording, args.workspace, ws, args.project, milestone)
        return CloseoutReport(0, patch)
    target = Ref("milestone", milestone.id, project=args.project)
    progress, tests, head = _evidence(args, ws)
    history = load_history(args.workspace, ws, args.project, milestone.id)
    if tests is not None:
        # Every feature the comparison lists, so also one that has left the milestone.
        listed = history.feature_ids(row.id for row in ws.features if target in row.milestones)
        rows = [row for row in ws.features if row.project == args.project and row.id in listed]
        # Uncut: a delivered item must name its tests, however many other features have some.
        found = match_tests(rows, tests, head, cut_to_size=False)
        progress = replace(progress, acceptance_tests=found)
    result = compare(ws, args.project, milestone, progress, history, head)
    data = asdict(result) | {
        "closeout": "not-recorded",
        "proposals": starting_proposals(ws, args.project, milestone),
        "omitted_issues": ws.omitted_issues,
    }
    text = closeout_text(result, evidence=args.repo is not None)
    return CloseoutReport(1 if ws.issues else 0, text, data, ws.issues, ws.omitted_issues)


def _line_text(row: Line) -> list[str]:
    head = f"  {row.name}  {_WORDINGS.get(row.wording, row.wording)}"
    if row.delivery:
        head += f"  {row.delivery}"
    if row.evidence:
        head += f"  {', '.join(row.evidence)}"
    if row.wording in ("unchanged", "no-approved-version"):
        return [head, f"    now       {row.now or '(none)'}"]
    lines = [
        head,
        f"    approved  {row.approved or '(none)'}",
        f"    now       {row.now or '(none)'}",
    ]
    if row.approved == row.now:
        lines.append("    the difference is not shown: it is cut, redacted or a line break")
    return lines


def _record_text(row: RecordCloseout, *, planned: bool) -> list[str]:
    parts = [row.ref]
    if row.scope != "unknown":
        parts.append(_SCOPES.get(row.scope, row.scope))
    if row.delivery:
        parts.append(row.delivery)
    if row.state:
        parts.append(f"state {row.state}")
    lines = ["  ".join(parts)]
    if row.evidence:
        lines.append(f"  recorded evidence  {', '.join(row.evidence)}")
    if (approval := row.approval) is None:
        why = "not compared" if row.reason == UNREADABLE_NOW else "no approved version to compare"
        lines.append(f"  {why}: {row.reason}")
    else:
        decided = f", decided {approval.decided_on}" if approval.decided_on else ""
        lines.append(
            f"  approved version  commit:{approval.commit} of {approval.committed_on}, "
            f"{approval.decision} for {approval.feature}{decided}"
        )
        if row.reason:
            lines.append(f"  not compared: {row.reason}")
        elif planned and row.scope == "unknown":
            lines.append(f"  {_UNKNOWN_SCOPE}")
    if row.revision is None and row.reason != UNREADABLE_NOW:
        lines.append("  the record no longer exists")
    return [*lines, *(text for item in row.lines for text in _line_text(item))]


def closeout_text(result: Closeout, *, evidence: bool) -> str:
    """Return the terminal report, with every line escaped."""
    source = f"recorded, repository HEAD {result.evidence_revision or 'unknown'}"
    if not evidence:
        source = "not supplied; only acceptance and Decisions in the workspace count"
    lines = [
        f"evidence  {source}",
        "  evidence names an item by its ID; it does not say which wording was tested or accepted",
    ]
    planned = result.records[0].approval is not None  # the milestone has an approved version
    for row in result.records:
        lines += _record_text(row, planned=planned)
    if result.unreadable_approved:
        lines.append(f"{_UNKNOWN_SCOPE}  {', '.join(result.unreadable_approved)}")
    if result.omitted:
        counts = (f"{count} {kind.replace('_', ' ')}" for kind, count in result.omitted.items())
        lines.append(f"not shown  {', '.join(counts)}")
    return "".join(f"{safe(line)}\n" for line in (*lines, *_FOOTER))
