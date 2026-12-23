"""``etat-major task context``: print the context pack of one task for a person to copy."""

import sys
from argparse import ArgumentParser, Namespace
from collections import Counter
from pathlib import Path

from etat_major.acceptance_tests import ACCEPTANCE_TESTS_LABEL, match_tests, supplied_revision
from etat_major.context_pack import COMMAND, pack_text, task_key
from etat_major.context_pack_records import PackIndex, PackSource
from etat_major.evidence import ArchitectureIndexes, derive_progress
from etat_major.evidence_git import EMPTY_GIT_EVIDENCE, load_git
from etat_major.evidence_records import load_prs, load_releases
from etat_major.junit_xml import load_junit
from etat_major.planning_issues import RefreshIssueLog, project_issue_filter
from etat_major.planning_view import _scoped_intent
from etat_major.research_brief import _write_brief
from etat_major.workspace import load_workspace


def task_parser(parser: ArgumentParser) -> None:
    context = parser.add_subparsers(dest="action", required=True).add_parser(
        "context", help="print one task's context pack as Markdown to copy; nothing is sent"
    )
    context.add_argument("ref", help="task:<project>/<id>")
    context.add_argument("--workspace", type=Path, required=True, help="intent workspace directory")
    context.add_argument("--junit-revision", help="full commit SHA the --junit file was run at")
    for flag, description in (
        ("repo", "local repository for Git evidence"),
        ("prs", "recorded pull request JSON"),
        ("releases", "recorded release JSON"),
        ("junit", "recorded JUnit XML whose tests name acceptance items"),
        ("out", "new file to write instead of stdout; an existing one is refused"),
    ):
        context.add_argument(f"--{flag}", type=Path, help=description)


def _inputs(args: Namespace) -> tuple[tuple[str, str], ...]:
    supplied = {
        "Local Git": args.repo,
        "Pull requests": args.prs,
        "Releases": args.releases,
        ACCEPTANCE_TESTS_LABEL: args.junit,
    }
    return tuple((name, "recorded" if path else "missing") for name, path in supplied.items())


def _load(args: Namespace, key: str) -> PackIndex:
    """Read the project's records and evidence the way Planning does."""
    project = key.partition("/")[0]
    revision = supplied_revision(str(COMMAND), args.junit, args.junit_revision)
    shared: Counter[str] = Counter()
    accept = project_issue_filter(project, shared, RefreshIssueLog())
    inventory = load_workspace(args.workspace, issue_filter=accept)
    prs = load_prs(args.prs) if args.prs is not None else ()
    releases = load_releases(args.releases) if args.releases is not None else ()
    git = EMPTY_GIT_EVIDENCE
    if args.repo is not None:
        known = frozenset(f"{task.project}/{task.id}" for task in inventory.tasks)
        git = load_git(args.repo, prs, releases, known)
    scoped = _scoped_intent(inventory, project)
    report = derive_progress(scoped, git, prs, (), None, ArchitectureIndexes())
    tests = None
    if args.junit is not None:
        junit = load_junit(args.junit, revision=revision)
        tests = match_tests(inventory.features, junit, git.head, project=project)
    problems = bool(inventory.issues or inventory.omitted_issues or shared)
    return PackIndex(PackSource(inventory, report, tests, git.head, _inputs(args), problems))


def run_task(args: Namespace) -> int:
    key = task_key(args.ref)
    index = _load(args, key)
    text = pack_text(index, key)
    if args.out is None:
        sys.stdout.write(text)
    else:
        _write_brief(args.out, text)
    if index.source.problems:
        print(
            "warning: some records have problems, so the pack may be incomplete; "
            "run etat-major workspace validate",
            file=sys.stderr,
        )
    return 0
