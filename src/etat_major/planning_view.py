"""Build a sanitized, project-scoped snapshot from local intent and recorded evidence."""

import re
from argparse import ArgumentParser, Namespace
from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, field, fields, replace
from functools import partial
from pathlib import Path
from typing import Literal

from etat_major.acceptance_tests import (
    ACCEPTANCE_TESTS_LABEL,
    AcceptanceTests,
    match_tests,
    supplied_revision,
)
from etat_major.components import MAX_PROJECT_ID_LENGTH, ComponentModel, load_components
from etat_major.components_seed import PROPOSAL_KIND
from etat_major.context_pack_html import ContextPacks
from etat_major.context_pack_records import PackSource
from etat_major.discover_view import DiscoverView, build_discover_page
from etat_major.evidence import (
    ArchitectureIndexes,
    ProgressEvidence,
    ProgressReport,
    Rung,
    derive_progress,
)
from etat_major.evidence_git import EMPTY_GIT_EVIDENCE, load_git
from etat_major.evidence_records import GeneratedArtifact, load_prs, load_releases
from etat_major.execution_links import (
    EXECUTION_LINKS_LABEL,
    ExecutionLinks,
    codeman_origin,
    load_execution_links,
)
from etat_major.floorplan import load_graph_recording
from etat_major.junit_xml import JUnitReport, load_junit
from etat_major.localfiles import entry_mode, open_directory
from etat_major.manual_review import MANUAL_REVIEW_LABEL, ManualReview, load_manual_review
from etat_major.meute import MeuteEvidence, MeuteSnapshot, load_meute
from etat_major.planning_architecture import ArchRow, architecture_rows, outside_link_counts
from etat_major.planning_checkpoints import CheckpointLinks, checkpoint_links
from etat_major.planning_diagrams import Diagrams, load_diagrams
from etat_major.planning_issues import (
    RefreshDiagnostics,
    RefreshIssueLog,
    issue_summary,
    planning_path,
    planning_text,
    project_issue_filter,
    public_issue,
)
from etat_major.planning_roadmap import Roadmap, build_roadmap
from etat_major.portfolio import IssueLog, Portfolio, build_portfolio
from etat_major.records import Feature
from etat_major.refs import PROJECT_ID
from etat_major.review_changes import ReviewChanges, changes_for, load_review_changes
from etat_major.taskfile import TaskFileError
from etat_major.text_safety import safe
from etat_major.trace import trace_feature
from etat_major.trail import load_wiring_recording
from etat_major.understand import Understand, build
from etat_major.workspace import Issue, Workspace, feature_ref, load_workspace

MEUTE_SOURCE_LABEL = "Meute reports"
PLANNING_SCHEMA = "etat-major/planning@1"
_OPTIONAL_KEYS = ("meute", "manual_review", "execution_links", "roadmap", "acceptance_tests")


@dataclass(frozen=True)
class PlanningInputs:
    workspace: Path
    project: str
    components: Path | None = None
    graph: Path | None = None
    trail: Path | None = None
    repo: Path | None = None
    prs: Path | None = None
    releases: Path | None = None
    meute: Path | None = None
    manual_review: Path | None = None
    execution_links: Path | None = None
    codeman_origin: str | None = None
    immutable_source: Path | None = None
    source_revision: str | None = None
    floorplan_revision: str | None = None
    trail_revision: str | None = None
    junit: Path | None = None
    junit_revision: str | None = None
    junit_startup_digest: str | None = None  # the bytes that junit_revision was given for
    portfolio: bool = False  # also describe the other projects, for the portfolio page


@dataclass(frozen=True)
class SourceRow:
    label: str
    status: Literal["recorded", "missing", "invalid"]


@dataclass(frozen=True)
class FeatureRow:
    id: str
    title: str
    status: str
    state: str
    outcome: str | None
    tasks: tuple[str, ...]
    architecture: tuple[ArchRow, ...]
    review_changes: ReviewChanges | None = None  # only for an accepted feature


@dataclass(frozen=True)
class ComponentRow:
    id: str
    label: str
    kind: str
    paths: tuple[str, ...]
    parent: str | None
    provenance: str
    owner: str | None
    summary: str | None
    summary_provenance: str | None
    reviewed: bool


@dataclass(frozen=True)
class TaskRow:
    id: str
    title: str
    state: str
    evidence: ProgressEvidence
    review_changes: ReviewChanges | None = None  # only for an accepted task


@dataclass(frozen=True)
class PlanningView:
    project: str
    features: tuple[FeatureRow, ...]
    components: tuple[ComponentRow, ...]
    tasks: tuple[TaskRow, ...]
    sources: tuple[SourceRow, ...]
    issues: tuple[Issue, ...]
    version: Literal[1] = 1
    meute: MeuteEvidence | None = None
    manual_review: ManualReview | None = None
    execution_links: ExecutionLinks | None = None
    roadmap: Roadmap | None = None
    acceptance_tests: AcceptanceTests | None = None
    _understand: Understand | None = field(default=None, repr=False, compare=False)
    _discover: DiscoverView | None = field(default=None, repr=False, compare=False)
    _diagrams: Diagrams | None = field(default=None, repr=False, compare=False)
    _outside_links: Mapping[str, int] | None = field(default=None, repr=False, compare=False)
    _checkpoint_links: CheckpointLinks | None = field(default=None, repr=False, compare=False)
    _portfolio: Portfolio | None = field(default=None, repr=False, compare=False)
    _context_packs: ContextPacks | None = field(default=None, repr=False, compare=False)
    _junit_digest: str | None = field(default=None, repr=False, compare=False)
    _refresh_diagnostics: RefreshDiagnostics | None = field(default=None, repr=False, compare=False)


def _load_component_model(
    inputs: PlanningInputs, sources: list[SourceRow], issues: list[Issue]
) -> ComponentModel | None:
    path = inputs.components or inputs.workspace / "components" / f"{inputs.project}.yaml"
    model = None
    label = "Component declarations"
    try:
        with open_directory(path.parent) as fd:
            entry_mode(path, fd)
            model, diagnostics = load_components(path, dir_fd=fd)
            issues.extend(diagnostics)
    except FileNotFoundError:
        if inputs.components is None:
            sources.append(SourceRow(label, "missing"))
            return None
        issues.append(Issue(path.name, "file", "configured component file is missing"))
    except (OSError, ValueError):
        issues.append(Issue(path.name, "file", "cannot open component file without symlinks"))
    if model and model.project != inputs.project:
        issues.append(Issue(path.name, "project", "expected the configured project"))
        model = None
    sources.append(SourceRow(label, "recorded" if model else "invalid"))
    return model


def _recorded[T](
    label: str,
    path: Path | None,
    load: Callable[[Path], T],
    sources: list[SourceRow],
    issues: list[Issue],
    *,
    fallback: T,
    report_missing: bool = False,
) -> T:
    if path is None:
        sources.append(SourceRow(label, "missing"))
        return fallback
    try:
        value = load(path)
    except TaskFileError as exc:
        missing = report_missing and isinstance(exc.__context__, FileNotFoundError)
        sources.append(SourceRow(label, "missing" if missing else "invalid"))
        issues.append(Issue(exc.filename, exc.field_name, exc.message))
        return fallback
    sources.append(SourceRow(label, "recorded"))
    return value


def _scoped_intent(ws: Workspace, project: str) -> Workspace:
    features: dict[str, Feature] = {}
    for feature in ws.features:
        if feature.project == project:
            features.setdefault(feature.id, feature)
    return replace(ws, features=tuple(features.values()))


def _feature_row(
    ws: Workspace,
    feature: Feature,
    state: str,
    indexes: ArchitectureIndexes,
    model: ComponentModel | None,
    reviews: Mapping[str, ReviewChanges],
) -> FeatureRow:
    trace = trace_feature(
        ws,
        indexes.graph,
        feature_ref(feature),
        trail=indexes.trail,
        components={model.project: model} if model is not None else None,
    )
    return FeatureRow(
        f"{feature.project}/{feature.id}",
        planning_text(feature.title),
        feature.status,
        state,
        planning_text(feature.outcome, multiline=True) if feature.outcome else None,
        tuple(
            dict.fromkeys(
                f"{ref.project}/{ref.id}" for ref in feature.tasks if ref.project == feature.project
            )
        ),
        architecture_rows(trace.architecture, feature.project),
        changes_for(feature, reviews),
    )


def _component_rows(model: ComponentModel | None) -> tuple[ComponentRow, ...]:
    if model is None:
        return ()
    return tuple(
        ComponentRow(
            f"{model.project}/{row.id}",
            planning_text(row.label),
            planning_text(row.kind),
            tuple(map(planning_path, row.paths)),
            f"{model.project}/{row.parent}" if row.parent else None,
            "proposed" if row.kind == PROPOSAL_KIND else "declared",
            planning_text(row.owner) if row.owner else None,
            planning_text(row.summary.text, multiline=True) if row.summary else None,
            row.summary.provenance if row.summary else None,
            bool(row.summary and row.summary.reviewed_on),
        )
        for row in model.components
    )


def _public_rung(rung: Rung, *, generated: bool) -> Rung:
    if isinstance(rung, str):
        return rung
    if generated:
        return tuple(map(safe, rung))
    return tuple(planning_text(ref, prose=False) for ref in rung)


def _public_evidence(evidence: ProgressEvidence) -> ProgressEvidence:
    return ProgressEvidence(
        **{
            field.name: _public_rung(
                getattr(evidence, field.name), generated=field.name == "generated"
            )
            for field in fields(evidence)
        }
    )


def _public_meute(snapshot: MeuteEvidence | None) -> MeuteEvidence | None:
    if snapshot is None:
        return None
    reports = tuple(
        replace(report, task=None)
        if report.task is not None and report.task.partition("/")[0] != snapshot.project
        else report
        for report in snapshot.reports
    )
    return replace(snapshot, reports=reports)


def _load_supplemental(
    inputs: PlanningInputs, tasks: set[str], sources: list[SourceRow], issues: list[Issue]
) -> tuple[MeuteSnapshot | None, ManualReview | None]:
    meute = manual = None
    if (path := inputs.meute) is not None:
        load = partial(load_meute, project=inputs.project)
        meute = _recorded(MEUTE_SOURCE_LABEL, path, load, sources, issues, fallback=None)
    if (path := inputs.manual_review) is not None:
        read = partial(load_manual_review, project=inputs.project, tasks=tasks)
        manual = _recorded(MANUAL_REVIEW_LABEL, path, read, sources, issues, fallback=None)
    return meute, manual


def _load_junit(
    inputs: PlanningInputs, sources: list[SourceRow], issues: list[Issue]
) -> JUnitReport | None:
    revision = supplied_revision("serve", inputs.junit, inputs.junit_revision)
    if inputs.junit is None:
        return None
    read = partial(load_junit, revision=revision, startup_digest=inputs.junit_startup_digest)
    return _recorded(ACCEPTANCE_TESTS_LABEL, inputs.junit, read, sources, issues, fallback=None)


def _load_execution_links(
    inputs: PlanningInputs,
    tasks: set[str],
    sources: list[SourceRow],
    issues: list[Issue],
) -> ExecutionLinks | None:
    origin = codeman_origin(inputs.codeman_origin)
    if inputs.execution_links is None:
        return None
    read = partial(load_execution_links, project=inputs.project, tasks=tasks, origin=origin)
    return _recorded(
        EXECUTION_LINKS_LABEL, inputs.execution_links, read, sources, issues, fallback=None
    )


def _load_indexes(
    inputs: PlanningInputs, sources: list[SourceRow], issues: list[Issue]
) -> tuple[ArchitectureIndexes, tuple[str | None, str | None]]:
    read = partial(
        _recorded, sources=sources, issues=issues, fallback=(None, None), report_missing=True
    )
    graph, graph_digest = read("Floorplan graph", inputs.graph, load_graph_recording)
    trail, trail_digest = read("Trail wiring", inputs.trail, load_wiring_recording)
    return ArchitectureIndexes(graph, trail), (graph_digest, trail_digest)


def _task_rows(
    report: ProgressReport, titles: dict[str, str], reviews: Mapping[str, ReviewChanges | None]
) -> tuple[TaskRow, ...]:
    return tuple(
        TaskRow(
            row.key,
            titles[row.key],
            row.state,
            _public_evidence(row.evidence),
            reviews.get(row.key),
        )
        for row in report.tasks
        if row.key in titles
    )


def load_planning_view(inputs: PlanningInputs) -> PlanningView:
    project = inputs.project
    if len(project) > MAX_PROJECT_ID_LENGTH or not re.fullmatch(PROJECT_ID, project):
        raise TaskFileError(Path("serve"), "project", "expected a project identifier")
    shared: Counter[str] = Counter()
    refresh = RefreshIssueLog()
    issue_filter = project_issue_filter(project, shared, refresh)
    log = IssueLog() if inputs.portfolio else None
    issue_filter = log.observe(issue_filter) if log is not None else issue_filter
    inventory = load_workspace(inputs.workspace, issue_filter=issue_filter)
    ws = _scoped_intent(inventory, project)
    sources: list[SourceRow] = []
    workspace_issues = (*ws.issues, *issue_summary(shared, ws.omitted_issues))
    issues: list[Issue] = []
    model = _load_component_model(inputs, sources, issues)
    titles = {
        f"{t.project}/{t.id}": planning_text(t.title) for t in ws.tasks if t.project == project
    }
    if not (model or ws.features or titles or any(p == project for p, _ in ws.milestones)):
        raise TaskFileError(Path("serve"), "project", "no records for the configured project")
    indexes, digests = _load_indexes(inputs, sources, issues)
    prs = _recorded("Pull requests", inputs.prs, load_prs, sources, issues, fallback=())
    releases = _recorded("Releases", inputs.releases, load_releases, sources, issues, fallback=())
    known = frozenset(f"{t.project}/{t.id}" for t in ws.tasks)
    git = _recorded(
        "Local Git",
        inputs.repo,
        lambda path: load_git(path, prs, releases, known),
        sources,
        issues,
        fallback=EMPTY_GIT_EVIDENCE,
    )
    task_keys = set(titles)
    meute, manual = _load_supplemental(inputs, task_keys, sources, issues)
    artifacts = (GeneratedArtifact(manual.task, manual.ref),) if manual is not None else ()
    report = derive_progress(ws, git, prs, artifacts, None, indexes, meute=meute)
    reviews = load_review_changes(inputs.workspace, ws, project)
    accepted = {f"{t.project}/{t.id}": changes_for(t, reviews) for t in ws.tasks}
    features = tuple(
        _feature_row(ws, feature, row.state, indexes, model, reviews)
        for feature, row in zip(ws.features, report.features, strict=True)
    )
    execution = _load_execution_links(inputs, task_keys, sources, issues)
    roadmap = build_roadmap(ws, project, report)
    junit = _load_junit(inputs, sources, issues)
    recorded_tests = None
    if junit is not None:  # the inventory still holds features that repeat an id
        recorded_tests = match_tests(inventory.features, junit, git.head, project=project)
    evidence_inputs = tuple((row.label, row.status) for row in sources)
    problems = bool(ws.issues or ws.omitted_issues or shared)
    pack_source = PackSource(inventory, report, recorded_tests, git.head, evidence_inputs, problems)
    portfolio = None
    if log is not None:
        portfolio = build_portfolio(inputs.workspace, inventory, project, (report, roadmap), log)
    for issue in issues:
        refresh.record(issue)
    return PlanningView(
        project,
        features,
        _component_rows(model),
        _task_rows(report, titles, accepted),
        tuple(sources),
        tuple(map(public_issue, (*workspace_issues, *issues))),
        _understand=build(inputs, model, indexes, sources, digests, git.head),
        _discover=build_discover_page(
            ws,
            project,
            sum(shared.values()),
            workspace=inputs.workspace,
            inventory=inventory,
            reviews=reviews,
        ),
        meute=_public_meute(report.meute),
        manual_review=manual,
        execution_links=execution,
        roadmap=roadmap,
        acceptance_tests=recorded_tests,
        _junit_digest=junit.digest if junit is not None else None,
        _diagrams=load_diagrams(inputs.workspace, project),
        _outside_links=outside_link_counts(ws.features),
        _checkpoint_links=checkpoint_links(ws, project),
        _portfolio=portfolio,
        _context_packs=ContextPacks(pack_source, project),
        _refresh_diagnostics=refresh.snapshot(),
    )


def inputs_parser(parser: ArgumentParser) -> None:
    parser.add_argument("--workspace", type=Path, required=True, help="intent workspace directory")
    parser.add_argument("--project", required=True, help="project identifier in the workspace")
    parser.add_argument("--codeman-origin", help="trusted HTTPS origin for session context")
    parser.add_argument("--junit-revision", help="full commit SHA the --junit file was run at")
    for artifact in ("source", "floorplan", "trail"):
        parser.add_argument(
            f"--{artifact}-revision", help=f"trusted {artifact} snapshot commit SHA"
        )
    for flag, description in (
        ("immutable-source", "immutable source snapshot directory for excerpts"),
        ("components", "component YAML (defaults to workspace/components/PROJECT.yaml)"),
        ("graph", "recorded Floorplan graph"),
        ("trail", "recorded Trail wiring"),
        ("repo", "local repository for Git evidence"),
        ("prs", "recorded pull request JSON"),
        ("releases", "recorded release JSON"),
        ("meute", "recorded Meute snapshot YAML"),
        ("manual-review", "recorded manual Anthropic API review YAML"),
        ("execution-links", "recorded task execution links YAML"),
        ("junit", "recorded JUnit XML whose tests name acceptance items"),
    ):
        parser.add_argument(f"--{flag}", type=Path, help=description)


def inputs_from_args(args: Namespace) -> PlanningInputs:
    return PlanningInputs(
        args.workspace,
        args.project,
        args.components,
        args.graph,
        args.trail,
        args.repo,
        args.prs,
        args.releases,
        args.meute,
        args.manual_review,
        immutable_source=args.immutable_source,
        source_revision=args.source_revision,
        floorplan_revision=args.floorplan_revision,
        trail_revision=args.trail_revision,
        execution_links=args.execution_links,
        codeman_origin=args.codeman_origin,
        junit=args.junit,
        junit_revision=args.junit_revision,
    )


def planning_payload(view: PlanningView) -> dict:
    private = tuple(row.name for row in fields(view) if row.name.startswith("_"))
    payload = asdict(replace(view, **dict.fromkeys(private)))
    for field_name in private:
        payload.pop(field_name)
    for field_name in _OPTIONAL_KEYS:
        if payload[field_name] is None:
            payload.pop(field_name)
    for row in (*payload["features"], *payload["tasks"]):
        if row["review_changes"] is None:
            row.pop("review_changes")
    return {"schema": PLANNING_SCHEMA, **payload}
