"""Compute what a research or decision record led to (docs/TRACEABILITY.md).

Pure and read-only. A stated outcome is always ``unverified``: this trace reads intent, so it
cannot show that an outcome was met.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from etat_major.floorplan import FloorplanIndex
from etat_major.records import Decision, Feature
from etat_major.refs import Ref
from etat_major.text_safety import bounded_repr
from etat_major.trace import (
    ARCHITECTURE_PROBLEM_STATES,
    ArchLine,
    DecisionLine,
    LinkLine,
    ResearchLine,
    TraceError,
    _architecture_line,
    _decision_line,
    _research_line,
    _warnings,
)
from etat_major.trail import SymbolIndex
from etat_major.workspace import Workspace, feature_ref, link_warnings, linked_decisions

if TYPE_CHECKING:
    from etat_major.components import ComponentModel

RECORD_KINDS = frozenset({"research", "decision"})


@dataclass(frozen=True)
class ReachedBy:
    """The link that connects a feature to the traced record."""

    ref: Ref
    status: str
    listed_by: str  # both | feature | decision


@dataclass(frozen=True)
class OutcomeLine:
    text: str
    state: str = "unverified"


@dataclass(frozen=True)
class FeatureLine:
    ref: Ref
    found: bool
    status: str
    provenance: str
    title: str
    reached_by: tuple[ReachedBy, ...]
    outcome: OutcomeLine | None = None
    architecture: tuple[ArchLine, ...] = ()
    tasks: tuple[LinkLine, ...] = ()


@dataclass(frozen=True)
class Consequences:
    subject: Ref
    research: tuple[ResearchLine, ...]
    decisions: tuple[DecisionLine, ...]
    features: tuple[FeatureLine, ...]
    warnings: tuple[str, ...]

    @property
    def has_problems(self) -> bool:
        return (
            any(not r.found for r in self.research)
            or any(c.state == "missing" for d in self.decisions for c in d.cites)
            or any(not f.found for f in self.features)
            or any(
                a.state in ARCHITECTURE_PROBLEM_STATES
                for f in self.features
                for a in f.architecture
            )
        )


def _subject_decisions(ws: Workspace, ref: Ref) -> tuple[Decision, ...]:
    """The decisions that cite the research, or the decision itself."""
    if ref.kind == "research":
        found = ws.get_research(ref.id) is not None
        decisions = tuple(d for d in ws.decisions if ref.id in {e.id for e in d.evidence})
    else:
        decision = ws.get_decision(ref.id)
        found = decision is not None
        decisions = (decision,) if decision is not None else ()
    if not found:
        raise TraceError(f"{bounded_repr(str(ref))} not found in the workspace")
    return decisions


def _reached_by(
    ws: Workspace, scoped: Workspace, feature: Feature, subject: Ref
) -> Iterator[ReachedBy]:
    """Links from the feature to the scoped decisions, then its own citations of the research."""
    listed = {d.id for d in feature.decisions}
    for decision in linked_decisions(scoped, feature):
        back = feature_ref(feature) in decision.features
        side = "decision" if decision.id not in listed else "both" if back else "feature"
        yield ReachedBy(Ref("decision", decision.id), decision.status, side)
    research = ws.get_research(subject.id) if subject.kind == "research" else None
    if research is not None:
        for ref in dict.fromkeys(r for r in feature.research if r.id == subject.id):
            yield ReachedBy(ref, research.status, "feature")


def _missing_features(ws: Workspace, decisions: tuple[Decision, ...]) -> tuple[FeatureLine, ...]:
    missing: dict[Ref, dict[ReachedBy, None]] = {}
    for d in decisions:
        for ref in d.features:
            if ws.get_feature_by_ref(ref) is None:
                link = ReachedBy(Ref("decision", d.id), d.status, "decision")
                missing.setdefault(ref, {})[link] = None
    return tuple(
        FeatureLine(ref, False, "missing", "unverified", "", tuple(links))
        for ref, links in missing.items()
    )


def trace_consequences(
    ws: Workspace,
    graph: FloorplanIndex | None,
    ref: Ref,
    *,
    trail: SymbolIndex | None = None,
    components: Mapping[str, ComponentModel] | None = None,
) -> Consequences:
    decisions = _subject_decisions(ws, ref)
    scoped = replace(ws, decisions=decisions)
    reached = [(f, tuple(_reached_by(ws, scoped, f, ref))) for f in ws.features]
    reached = [(feature, links) for feature, links in reached if links]
    features = tuple(
        FeatureLine(
            feature_ref(f),
            True,
            f.status,
            "human",
            f.title,
            links,
            OutcomeLine(f.outcome) if f.outcome else None,
            tuple(_architecture_line(a, graph, None, trail, components) for a in f.architecture),
            tuple(LinkLine(task, "unverified") for task in f.tasks),
        )
        for f, links in reached
    )
    relation = "cites" if ref.kind == "research" else "subject"
    lines = tuple(_decision_line(ws, d, relation) for d in decisions)
    cited = [ref.id] if ref.kind == "research" else [e.id for d in decisions for e in d.evidence]
    one_sided = tuple(str(w) for f, _ in reached for w in link_warnings(scoped, f))
    return Consequences(
        subject=ref,
        research=tuple(
            _research_line(Ref("research", i), ws.get_research(i)) for i in dict.fromkeys(cited)
        ),
        decisions=lines,
        features=features + _missing_features(ws, decisions),
        warnings=_warnings(ws, lines) + one_sided,
    )
