"""The requests each feature lists, for the Discover page and export.

A feature lists a request its record references, plus the duplicates a person grouped
under that request. Features and requests keep their record order; the count is context
and never orders or scores anything.
"""

from dataclasses import dataclass
from datetime import date

from etat_major.planning_issues import planning_text
from etat_major.records import Feature, Finding
from etat_major.text_safety import public_source_url
from etat_major.workspace import Workspace

MAX_FEATURE_REQUESTS = 50


@dataclass(frozen=True)
class RequestInfo:
    origin: str | None
    requested_on: date | None
    same_as: str | None


@dataclass(frozen=True)
class RequestRow:
    ref: str
    text: str
    source: str | None
    origin: str | None
    requested_on: date | None
    unsourced: bool
    same_as: str | None
    status: str
    provenance: str


@dataclass(frozen=True)
class RequestGroup:
    feature: str
    title: str
    context_count: int  # context only, never a priority or a score
    requests: tuple[RequestRow, ...]
    omitted_requests: int


def _text(value: str) -> str:
    return planning_text(value, match_escaped=True)


def request_info(finding: Finding) -> RequestInfo | None:
    request = finding.request
    if request is None:
        return None
    origin = _text(request.origin) if request.origin else None
    return RequestInfo(origin, request.requested_on, request.same_as)


def _rows(ws: Workspace) -> list[tuple[str, str, RequestRow]]:
    """Every request in record order, with its record ID and finding ID."""
    rows = []
    for research in ws.research:
        for finding in research.findings:
            info = request_info(finding)
            if info is None:
                continue
            source = None if finding.source is None else public_source_url(finding.source)
            row = RequestRow(
                f"research:{research.id}#{finding.id}",
                planning_text(finding.text, multiline=True, match_escaped=True),
                source,
                info.origin,
                info.requested_on,
                research.is_unsourced(finding),
                info.same_as,
                research.status,
                research.provenance,
            )
            rows.append((research.id, finding.id, row))
    return rows


def _group(feature: Feature, rows: list[tuple[str, str, RequestRow]]) -> RequestGroup | None:
    cited = {(ref.id, ref.fragment) for ref in feature.research}
    direct = {row.ref for rid, fid, row in rows if (rid, fid) in cited or (rid, None) in cited}
    listed = [row for _, _, row in rows if row.ref in direct or row.same_as in direct]
    if not listed:
        return None
    return RequestGroup(
        f"{feature.project}/{feature.id}",
        _text(feature.title),
        len(listed),
        tuple(listed[:MAX_FEATURE_REQUESTS]),
        max(0, len(listed) - MAX_FEATURE_REQUESTS),
    )


def request_groups(ws: Workspace) -> tuple[RequestGroup, ...]:
    rows = _rows(ws)
    if not rows:
        return ()
    features = sorted(ws.features, key=lambda f: (f.project, f.id))
    return tuple(group for feature in features if (group := _group(feature, rows)))
