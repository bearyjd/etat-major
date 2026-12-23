"""Answer "Module -> why" for one code reference (docs/TRACEABILITY.md).

Pure and read-only. A match is ``direct`` when a Feature's architecture link is the
reference itself, ``same_file`` when it names the same path but not the reference (the
file, or another symbol in it), and ``derived`` when only the component model connects them.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from etat_major.components import ComponentModel, Ownership
from etat_major.floorplan import FloorplanIndex
from etat_major.records import ArchitectureLink, Feature
from etat_major.refs import Ref
from etat_major.trace import ARCHITECTURE_PROBLEM_STATES, Trace, link_state, trace_record
from etat_major.trail import SymbolIndex
from etat_major.workspace import Workspace

CODE_KINDS = frozenset({"component", "fp:f", "trail"})
_FILE_KINDS = frozenset({"fp:f", "trail"})


@dataclass(frozen=True)
class Tie:
    """A path that several components claim equally, so none of them owns it."""

    path: str
    components: tuple[Ref, ...]


@dataclass(frozen=True)
class Match:
    ref: Ref
    relation: str
    state: str
    match: str  # direct | same_file | derived
    via: Ref | None = None  # the component behind a derived match
    provenance: str = "human"


@dataclass(frozen=True)
class FeatureReason:
    matches: tuple[Match, ...]
    trace: Trace


@dataclass(frozen=True)
class CodeTrace:
    ref: Ref
    state: str  # existing | missing | unverified
    component_matches: str  # checked | unverified
    owners: tuple[Ref, ...]
    ties: tuple[Tie, ...]
    features: tuple[FeatureReason, ...]

    @property
    def has_problems(self) -> bool:
        return self.state == "missing" or any(
            row.trace.has_missing_records
            or any(match.state in ARCHITECTURE_PROBLEM_STATES for match in row.matches)
            for row in self.features
        )


@dataclass(frozen=True)
class _Derivation:
    """What the component model adds to a query."""

    state: str = "unverified"
    owners: tuple[Ref, ...] = ()
    ties: tuple[Tie, ...] = ()
    owned_paths: frozenset[str] = frozenset()


def _ownerships(model: ComponentModel, paths: set[str]) -> dict[str, Ownership | None]:
    """Owner of each path, or None for a path that component models cannot express."""
    lookup = model.ownership_lookup()
    found: dict[str, Ownership | None] = {}
    for path in sorted(paths):
        try:
            found[path] = lookup(path)
        except ValueError:
            found[path] = None
    return found


def _tie(model: ComponentModel, path: str, owner: Ownership) -> Tie:
    refs = (Ref("component", ident, project=model.project) for ident in sorted(owner.ties))
    return Tie(path, tuple(refs))


def _derive_component(ws: Workspace, ref: Ref, model: ComponentModel) -> _Derivation:
    # Code paths are relative to one repository, so only this project's features count.
    paths = {
        link.ref.id
        for feature in ws.features
        if feature.project == ref.project
        for link in feature.architecture
        if link.ref.kind in _FILE_KINDS
    }
    found = _ownerships(model, paths)
    known = {path: owner for path, owner in found.items() if owner is not None}
    return _Derivation(
        state="checked" if len(known) == len(found) else "unverified",
        ties=tuple(_tie(model, p, owner) for p, owner in known.items() if ref.id in owner.ties),
        owned_paths=frozenset(
            path
            for path, owner in known.items()
            if owner.component and owner.component.id == ref.id
        ),
    )


def _derive_path(ws: Workspace, path: str, models: Mapping[str, ComponentModel]) -> _Derivation:
    # The path names no project, so any linked component without a model might own it.
    linked = {
        link.ref.project
        for feature in ws.features
        for link in feature.architecture
        if link.ref.kind == "component"
    }
    owners, ties, checked = [], [], linked <= models.keys()
    for _, model in sorted(models.items()):
        owner = _ownerships(model, {path})[path]
        if owner is None:
            checked = False
        elif owner.component is not None:
            owners.append(Ref("component", owner.component.id, project=model.project))
        elif owner.ties:
            ties.append(_tie(model, path, owner))
    # A model that claims no owner for the path may belong to another repository.
    checked = checked and bool(owners or ties)
    return _Derivation("checked" if checked else "unverified", tuple(owners), tuple(ties))


def _derive(ws: Workspace, ref: Ref, models: Mapping[str, ComponentModel]) -> _Derivation:
    if ref.kind != "component":
        return _derive_path(ws, ref.id, models)
    model = models.get(ref.project or "")
    return _Derivation() if model is None else _derive_component(ws, ref, model)


def _connection(
    query: Ref, feature: Feature, link: ArchitectureLink, derivation: _Derivation
) -> tuple[str, Ref | None] | None:
    if link.ref == query:
        return "direct", None
    if {query.kind, link.ref.kind} <= _FILE_KINDS and link.ref.id == query.id:
        return "same_file", None
    if link.ref in derivation.owners:
        return "derived", link.ref
    if (
        feature.project == query.project
        and link.ref.kind in _FILE_KINDS
        and link.ref.id in derivation.owned_paths
    ):
        return "derived", query
    return None


def _code_state(
    ref: Ref,
    graph: FloorplanIndex | None,
    trail: SymbolIndex | None,
    components: Mapping[str, ComponentModel] | None,
) -> str:
    # A "uses" link reads existing, stale or unverified, which is what a lookup needs.
    link = ArchitectureLink(ref=str(ref), relation="uses")
    state = link_state(link, graph, trail=trail, components=components)
    return "missing" if state == "stale" else state


def trace_code(
    ws: Workspace,
    ref: Ref,
    *,
    graph: FloorplanIndex | None = None,
    trail: SymbolIndex | None = None,
    components: Mapping[str, ComponentModel] | None = None,
) -> CodeTrace:
    """Find the features that link ``ref`` and why each was chosen."""
    derivation = _derive(ws, ref, components or {})
    rows = []
    for feature in sorted(ws.features, key=lambda row: (row.project, row.id)):
        matches = tuple(
            Match(
                link.ref,
                link.relation,
                link_state(link, graph, trail=trail, components=components),
                *found,
            )
            for link in feature.architecture
            if (found := _connection(ref, feature, link, derivation)) is not None
        )
        if matches:
            rows.append(FeatureReason(matches, trace_record(ws, feature)))
    return CodeTrace(
        ref,
        _code_state(ref, graph, trail, components),
        derivation.state,
        derivation.owners,
        derivation.ties,
        tuple(rows),
    )
