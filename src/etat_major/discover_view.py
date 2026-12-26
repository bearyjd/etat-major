"""Read-only Discover view model: research and decisions, labelled and bounded."""

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass, replace
from datetime import date
from itertools import groupby, zip_longest
from operator import itemgetter
from pathlib import Path
from types import MappingProxyType

from etat_major.discover_advice import AdviceRow, advice_row
from etat_major.discover_briefs import BriefRow, build_briefs
from etat_major.planning_issues import planning_text
from etat_major.records import Decision, Feature, ResearchArtifact
from etat_major.request_view import (
    RequestGroup,
    RequestInfo,
    request_groups,
    request_info,
)
from etat_major.research_brief import ambiguous_feature_ids, project_brief_text
from etat_major.review_changes import ReviewChanges, changes_for
from etat_major.taskfile import TaskFileError
from etat_major.text_safety import public_source_url
from etat_major.trace import cite
from etat_major.workspace import Workspace

DISCOVER_SCHEMA = "etat-major/discover@1"
MAX_QUERY = 128
MAX_RESEARCH = 200
MAX_DECISIONS = 200
MAX_FINDINGS = 50
MAX_UX_FINDINGS = 50
MAX_ALTERNATIVES = 20
MAX_CITES = 20
MAX_FEATURES = 20
_UNLINKED = "Not linked to a feature"
type _Reviews = Mapping[str, ReviewChanges]
_NO_REVIEWS: _Reviews = MappingProxyType({})
_OTHER_PROJECTS = "Linked only to features of other projects"


@dataclass(frozen=True)
class FindingRow:
    id: str
    text: str
    source: str | None
    source_date: date | None
    unsourced: bool
    kind: str | None = None
    capability: str | None = None  # page only: never part of the exported document
    request: RequestInfo | None = None  # exported only for an imported request


@dataclass(frozen=True)
class UxFinding:
    """A UI, UX or workflow finding with the labels of the research that holds it."""

    research_id: str
    research_status: str
    research_provenance: str
    finding: FindingRow


@dataclass(frozen=True)
class UxGroup:
    """UX findings cited by one feature record, or by none when ``feature`` is empty."""

    title: str
    findings: tuple[UxFinding, ...]
    feature: str | None = None


@dataclass(frozen=True)
class ResearchRow:
    id: str
    title: str
    status: str
    provenance: str
    project: str | None
    findings: tuple[FindingRow, ...]
    omitted_findings: int
    features: tuple[str, ...]
    review_changes: ReviewChanges | None = None  # only for a reviewed record


@dataclass(frozen=True)
class CiteRow:
    ref: str
    state: str  # ok | unsourced | missing: the citation resolves, nothing more
    status: str  # the cited research's own status, empty when missing
    provenance: str


@dataclass(frozen=True)
class DecisionRow:
    id: str
    question: str
    status: str
    decided_on: date | None
    chosen: str | None
    rationale: str | None
    alternatives: tuple[tuple[str, str], ...]
    omitted_alternatives: int
    cites: tuple[CiteRow, ...]
    omitted_cites: int
    features: tuple[str, ...]
    review_changes: ReviewChanges | None = None  # only for a decided record
    decided_name: str | None = None
    advice: AdviceRow | None = None  # only for a decision made on advice


@dataclass(frozen=True)
class DiscoverView:
    research: tuple[ResearchRow, ...]
    decisions: tuple[DecisionRow, ...]
    omitted_research: int = 0
    omitted_decisions: int = 0
    issue_count: int = 0
    query: str = ""
    # Page only: never part of the exported document.
    briefs: tuple[BriefRow, ...] = ()
    omitted_briefs: int = 0
    project_brief: str | None = None
    ux_groups: tuple[UxGroup, ...] = ()
    omitted_ux: int = 0
    requests_by_feature: tuple[RequestGroup, ...] = ()

    @property
    def has_data(self) -> bool:
        return bool(
            self.research or self.decisions or self.issue_count or self.briefs or self.project_brief
        )


def _text(value: str, *, multiline: bool = False) -> str:
    # The page has always redacted what the escaped form shows; keep that for the export too.
    return planning_text(value, multiline=multiline, match_escaped=True)


def _feature_labels(ws: Workspace, kind: str, record_id: str, direct) -> tuple[str, ...]:
    labels = {str(ref.project) + "/" + ref.id for ref in direct}
    for feature in ws.features:
        refs = feature.research if kind == "research" else feature.decisions
        if any(ref.id == record_id for ref in refs):
            labels.add(f"{feature.project}/{feature.id}")
    return tuple(sorted(labels)[:MAX_FEATURES])


def _finding(research: ResearchArtifact, finding) -> FindingRow:
    dates = {s.url: s.date for s in research.sources}
    kinds = {s.url: s.kind for s in research.sources}
    unsourced = research.is_unsourced(finding)
    source = None if finding.source is None else public_source_url(finding.source)
    # A request keeps its own date: two requests may share one URL.
    own_date = finding.request.requested_on if finding.request else None
    return FindingRow(
        finding.id,
        _text(finding.text, multiline=True),
        source,
        None if unsourced else own_date or dates.get(finding.source),
        unsourced,
        None if unsourced else kinds.get(finding.source),
        _text(finding.capability) if finding.capability else None,
        request_info(finding),
    )


def _research_row(ws: Workspace, research: ResearchArtifact, reviews: _Reviews) -> ResearchRow:
    findings = tuple(_finding(research, f) for f in research.findings[:MAX_FINDINGS])
    return ResearchRow(
        research.id,
        _text(research.title),
        research.status,
        research.provenance,
        research.project,
        findings,
        max(0, len(research.findings) - MAX_FINDINGS),
        _feature_labels(ws, "research", research.id, ()),
        changes_for(research, reviews),
    )


def _cite_row(ws: Workspace, ref) -> CiteRow:
    found = ws.get_research(ref.id)
    state = cite(ws, ref).state
    return CiteRow(
        _text(str(ref)), state, found.status if found else "", found.provenance if found else ""
    )


def _decision_row(ws: Workspace, d: Decision, reviews: _Reviews) -> DecisionRow:
    alternatives = tuple(
        (_text(a.option), _text(a.why_not, multiline=True)) for a in d.alternatives
    )
    return DecisionRow(
        d.id,
        _text(d.question),
        d.status,
        d.decided_on,
        _text(d.chosen, multiline=True) if d.chosen else None,
        _text(d.rationale, multiline=True) if d.rationale else None,
        alternatives[:MAX_ALTERNATIVES],
        max(0, len(alternatives) - MAX_ALTERNATIVES),
        tuple(_cite_row(ws, r) for r in d.evidence[:MAX_CITES]),
        max(0, len(d.evidence) - MAX_CITES),
        _feature_labels(ws, "decision", d.id, d.features),
        changes_for(d, reviews),
        _text(d.decided_name) if d.decided_name else None,
        advice_row(d.advice, _text),
    )


def _failed_records(ws: Workspace) -> int:
    shared = ("decisions", "research", "decision:", "research:")
    return sum(1 for issue in ws.issues if issue.path.startswith(shared))


def _cited_by(features: Iterable[Feature]) -> dict[str, list[tuple[str | None, str]]]:
    """Map each research ID to the (finding ID or None for all, feature key) that cite it."""
    cited = defaultdict(list)
    for feature in features:
        for ref in feature.research:
            cited[ref.id].append((ref.fragment, f"{feature.project}/{feature.id}"))
    return cited


def _ux_groups(
    ws: Workspace, shown: tuple[ResearchRow, ...], other_features: Iterable[Feature]
) -> tuple[tuple[UxGroup, ...], int]:
    """Group UX findings by citing feature; also count the entries left out."""
    if not shown:
        return (), 0
    cited, elsewhere = _cited_by(ws.features), _cited_by(other_features)
    entries = []
    # Pair by position, because records with a duplicate ID still load. Hidden ones pair with None.
    for research, row in zip_longest(ws.research, shown):
        kinds = {s.url: s.kind for s in research.sources}
        for finding, cell in zip_longest(research.findings, row.findings if row else ()):
            if kinds.get(finding.source) != "ux":
                continue
            wanted = (None, finding.id)
            keys = {key for part, key in cited.get(research.id, ()) if part in wanted}
            if not keys:
                other = any(part in wanted for part, _ in elsewhere.get(research.id, ()))
                keys = {_OTHER_PROJECTS if other else _UNLINKED}
            entries += [(key, (row, cell) if cell else None) for key in keys]
    # Features first, then the two groups without one; the sort keeps the record order.
    order = {_OTHER_PROJECTS: 1, _UNLINKED: 2}
    entries.sort(key=lambda entry: (order.get(entry[0], 0), entry[0]))
    visible = [(key, row) for key, row in entries if row is not None][:MAX_UX_FINDINGS]
    titles = {f"{f.project}/{f.id}": _text(f.title) for f in ws.features}
    groups = tuple(
        UxGroup(
            titles.get(key, key),
            tuple(UxFinding(r.id, r.status, r.provenance, f) for _, (r, f) in members),
            key if key in titles else None,
        )
        for key, members in groupby(visible, key=itemgetter(0))
    )
    return groups, len(entries) - len(visible)


def build_discover(
    ws: Workspace,
    filtered_issues: int = 0,
    *,
    other_features: Iterable[Feature] = (),
    reviews: _Reviews = _NO_REVIEWS,
) -> DiscoverView:
    """``filtered_issues`` counts decision/research issues the project filter moved out of ws.

    ``other_features`` are those of other projects, which the page counts but never names.
    """
    research = tuple(_research_row(ws, r, reviews) for r in ws.research[:MAX_RESEARCH])
    ux, omitted_ux = _ux_groups(ws, research, other_features)
    return DiscoverView(
        research,
        tuple(_decision_row(ws, d, reviews) for d in ws.decisions[:MAX_DECISIONS]),
        max(0, len(ws.research) - MAX_RESEARCH),
        max(0, len(ws.decisions) - MAX_DECISIONS),
        _failed_records(ws) + filtered_issues,
        ux_groups=ux,
        omitted_ux=omitted_ux,
        requests_by_feature=request_groups(ws),
    )


def build_discover_page(
    ws: Workspace,
    project: str,
    filtered_issues: int = 0,
    *,
    workspace: Path,
    inventory: Workspace,
    reviews: _Reviews = _NO_REVIEWS,
) -> DiscoverView:
    """``build_discover`` plus research briefs built from the full intent inventory."""
    expected = {feature.id for feature in ws.features if feature.project == project}
    ambiguous = ambiguous_feature_ids(workspace, project, expected)
    briefs, omitted = build_briefs(ws.features, project, ambiguous)
    project_brief = None
    try:
        project_brief = project_brief_text(workspace, project, inventory, ambiguous=ambiguous)
    except TaskFileError:
        pass  # The CLI reports the field that prevented generating a brief.
    return replace(
        build_discover(
            ws,
            filtered_issues,
            other_features=[f for f in inventory.features if f.project != project],
            reviews=reviews,
        ),
        briefs=briefs,
        omitted_briefs=omitted,
        project_brief=project_brief,
    )


def _searchable(row: DecisionRow) -> str:
    parts = [row.id, row.question, row.status, row.chosen or "", row.rationale or ""]
    parts.extend(part for pair in row.alternatives for part in pair)
    return "\n".join(parts).casefold()


def filter_decisions(view: DiscoverView, query: str) -> DiscoverView:
    if len(query) > MAX_QUERY or not query.isprintable() or "�" in query:
        raise ValueError("invalid query")
    needle = query.strip().casefold()
    rows = tuple(d for d in view.decisions if needle in _searchable(d))
    return replace(
        view, decisions=rows, query=query, project_brief=None if needle else view.project_brief
    )


def _plain(value):
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    return value


def discover_payload(view: DiscoverView) -> dict:
    """The JSON-safe Discover document shared by the CLI export (and any web route)."""
    data = asdict(view)
    for page_only in ("briefs", "omitted_briefs", "project_brief", "ux_groups", "omitted_ux"):
        del data[page_only]
    for research in data["research"]:
        for finding in research["findings"]:
            del finding["capability"]
            if finding["request"] is None:
                del finding["request"]
    if not data["requests_by_feature"]:
        del data["requests_by_feature"]
    for row in (*data["research"], *data["decisions"]):
        if row["review_changes"] is None:
            del row["review_changes"]
    for row in data["decisions"]:
        for optional in ("decided_name", "advice"):
            if row[optional] is None:
                del row[optional]
    return {"schema": DISCOVER_SCHEMA, "version": 1, **_plain(data)}
