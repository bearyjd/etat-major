"""Collect what the records say about one task, section by section.

Each entry names the record it comes from. A missing part becomes a sentence that says so.
Nothing here is stored, and nothing is concluded beyond the states Planning derives.
"""

from collections.abc import Iterable, Iterator
from dataclasses import fields

from etat_major.acceptance_tests import ItemTests
from etat_major.context_pack_records import EVIDENCE_INPUTS, Entry, TaskRecords
from etat_major.context_pack_text import Mode, shown_ref
from etat_major.record_proposal import exported_acceptance
from etat_major.records import Decision, Feature, Finding, ResearchArtifact
from etat_major.refs import Ref
from etat_major.trace import cite
from etat_major.workspace import Workspace, feature_ref

_MAX_REFS = 10


def _said(ref: object, what: str, text: str | None, mode: Mode = "prose") -> Entry:
    if text is None or not text.strip():
        return Entry(f"Not recorded in `{shown_ref(ref)}`: {what}.")
    return Entry(f"From `{shown_ref(ref)}`, {what}", text, mode)


def _missing(ref: object, owner: object) -> Entry:
    return Entry(f"`{shown_ref(ref)}` does not load as a record. `{shown_ref(owner)}` names it.")


def _copies(records: TaskRecords, refs: Iterable[object]) -> Iterator[Entry]:
    for ref in dict.fromkeys(map(str, refs)):
        if (count := records.index.copies[ref]) > 1:
            yield Entry(f"`{shown_ref(ref)}` is the ID of {count} records. Do not rely on it.")


def goal(records: TaskRecords) -> Iterator[Entry]:
    task = records.task
    yield _said(records.ref, "title", task.title)
    yield from _copies(records, map(feature_ref, records.features))
    for feature in records.features:
        ref = feature_ref(feature)
        state = records.index.states.get(f"{feature.project}/{feature.id}", "unverified")
        states = f"stored status `{feature.status}`, derived state `{state}`"
        yield _said(ref, f"title of a feature that lists this task, {states}", feature.title)
        yield _said(ref, "problem", feature.problem)
        yield _said(ref, "outcome", feature.outcome)
    if not records.features:
        yield Entry(
            f"No feature record of this project lists `{shown_ref(records.ref)}`, so the feature's "
            "problem, outcome, acceptance items, decisions and research are missing."
        )
    if records.outside:
        yield Entry(
            f"Features of other projects that list this task and are not shown: {records.outside}."
        )
    yield from _milestone(records)
    yield _said(records.ref, "notes", task.body)


def _milestone(records: TaskRecords) -> Iterator[Entry]:
    task = records.task
    if task.milestone is None:
        yield Entry(f"Not recorded in `{shown_ref(records.ref)}`: milestone.")
        return
    ref = Ref("milestone", task.milestone, project=task.project)
    milestone = records.index.milestone(task.project, task.milestone)
    if milestone is None:
        yield _missing(ref, records.ref)
        return
    yield _said(ref, f"title, horizon `{milestone.horizon}`", milestone.title)
    yield _said(ref, "outcome", milestone.outcome)


def _test_note(row: ItemTests | None) -> str:
    return f", recorded tests `{row.state}` (not acceptance)" if row is not None else ""


def acceptance(records: TaskRecords) -> Iterator[Entry]:
    task = records.task
    for number, text in enumerate(task.acceptance, 1):
        yield _said(records.ref, f"acceptance item {number}, `unverified`", text)
    if not task.acceptance:
        yield Entry(f"Not recorded in `{shown_ref(records.ref)}`: acceptance items.")
    for feature in records.features:
        ref, key = feature_ref(feature), f"{feature.project}/{feature.id}"
        for number, item in enumerate(feature.acceptance, 1):
            note = _test_note(records.index.tests.get((key, exported_acceptance(item)[0])))
            what = f"acceptance item {number}, `unverified`{note}"
            yield _said(ref, what, f"{item.id}: {item.text}")
        if not feature.acceptance:
            yield Entry(f"Not recorded in `{shown_ref(ref)}`: acceptance items.")
    yield from _checkpoint(records)


def _checkpoint(records: TaskRecords) -> Iterator[Entry]:
    task = records.task
    if task.checkpoint is None:
        yield Entry(f"Not recorded in `{shown_ref(records.ref)}`: checkpoint.")
        return
    milestone = records.index.milestone(task.project, task.milestone or "")
    steps = milestone.checkpoints if milestone is not None else ()
    ref = Ref("milestone", task.milestone, project=task.project) if task.milestone else None
    step = next((step for step in steps if step.id == task.checkpoint), None)
    if step is not None:
        what = f"checkpoint `{step.id}`, which needs recorded proof of kind `{step.proof}`"
        yield _said(ref, what, step.title)
        return
    if ref is None:
        reason = "the task names no milestone"
    elif milestone is None:
        reason = f"`{shown_ref(ref)}` does not load as a record"
    else:
        reason = f"`{shown_ref(ref)}` does not list it"
    named = f"`{shown_ref(records.ref)}` names the checkpoint `{shown_ref(task.checkpoint)}`"
    yield Entry(f"{named}, but {reason}.")


def _decided(decision: Decision) -> str:
    if decision.decided_by != "human":
        return "not decided by a person"
    when = f" on {decision.decided_on.isoformat()}" if decision.decided_on else ", date missing"
    return f"decided by a person{when}"


def _review(research: ResearchArtifact) -> str:
    """The labels every text of a research record carries, because its section may be cut."""
    return f"research `{research.status}`, provenance `{research.provenance}`"


def _cited_by(ws: Workspace, owner: Ref, ref: Ref) -> Entry:
    research, state = ws.get_research(ref.id), cite(ws, ref).state
    if research is None or state == "missing":
        return _missing(ref, owner)
    unsourced = ", finding `unsourced`" if state == "unsourced" else ""
    return Entry(f"`{shown_ref(owner)}` cites `{shown_ref(ref)}`: {_review(research)}{unsourced}.")


def _decision(ws: Workspace, decision: Decision) -> Iterator[Entry]:
    ref = Ref("decision", decision.id)
    yield _said(
        ref, f"question, status `{decision.status}`, {_decided(decision)}", decision.question
    )
    yield _said(ref, "choice", decision.chosen)
    state = "not chosen" if decision.decided_by == "human" else "not decided"
    for number, option in enumerate(decision.alternatives, 1):
        yield _said(ref, f"alternative {number}, {state}", option.option)
        yield _said(ref, f"reason against alternative {number}", option.why_not)
    if not decision.alternatives:
        yield Entry(f"Not recorded in `{shown_ref(ref)}`: alternatives.")
    yield _said(ref, "rationale", decision.rationale)
    for cited in dict.fromkeys(decision.evidence):
        yield _cited_by(ws, ref, cited)
    if not decision.evidence:
        yield Entry(f"Not recorded in `{shown_ref(ref)}`: cited research.")


def decisions(records: TaskRecords) -> Iterator[Entry]:
    yield from _copies(records, (Ref("decision", d.id) for d in records.decisions))
    for decision in records.decisions:
        yield from _decision(records.index.ws, decision)
    for ref in records.missing_decisions:
        yield Entry(f"`{shown_ref(ref)}` does not load as a record. A linked feature names it.")
    if not records.decisions and not records.missing_decisions:
        yield Entry("No decision is linked to this task through a feature.")


def _citations(records: TaskRecords) -> dict[str, tuple[Ref, str]]:
    """Map each cited research reference to itself and the first record that cites it."""
    pairs = [(ref, str(feature_ref(f))) for f in records.features for ref in f.research]
    pairs += [(ref, f"decision:{d.id}") for d in records.decisions for ref in d.evidence]
    cited: dict[str, tuple[Ref, str]] = {}
    for ref, owner in pairs:
        cited.setdefault(str(ref), (ref, owner))
    return cited


def _finding(research: ResearchArtifact, finding: Finding) -> Iterator[Entry]:
    ref = Ref("research", research.id, fragment=finding.id)
    dates = {source.url: source.date for source in research.sources}
    unsourced = research.is_unsourced(finding)
    labels = [_review(research)]
    labels += ["`unsourced`"] if unsourced else []
    labels.append(f"evidence `{finding.evidence}`" if finding.evidence else "evidence not classed")
    if finding.conflicts_with:
        labels.append(f"conflicting findings {len(finding.conflicts_with)}")
    yield _said(ref, f"finding, {', '.join(labels)}", finding.text)
    if not unsourced:
        day = dates[finding.source].isoformat()
        yield _said(ref, f"source dated {day}, not opened by État-major", finding.source, "url")


def cited_research(records: TaskRecords) -> Iterator[Entry]:
    cited = _citations(records)
    yield from _copies(records, (Ref("research", ref.id) for ref, _ in cited.values()))
    seen = set()
    for ref, owner in cited.values():
        research = records.index.ws.get_research(ref.id)
        wanted = [f for f in research.findings if ref.fragment in (None, f.id)] if research else []
        if research is None or (ref.fragment is not None and not wanted):
            yield _missing(ref, owner)
            continue
        if ref.fragment is None:
            yield _said(ref, f"title, {_review(research)}", research.title)
        for finding in wanted:
            if (research.id, finding.id) not in seen:
                seen.add((research.id, finding.id))
                yield from _finding(research, finding)
    if not cited:
        yield Entry("No research is cited by a linked feature or decision.")


def _dependency(records: TaskRecords, id_: str) -> Entry:
    key = f"{records.task.project}/{id_}"
    found = records.index.tasks.get(key)
    if not found:
        return _missing(f"task:{key}", records.ref)
    state = records.index.progress[key].state
    return _said(f"task:{key}", f"title of a dependency, derived state `{state}`", found[0].title)


def constraints(records: TaskRecords) -> Iterator[Entry]:
    task = records.task
    yield Entry(
        "No record type holds general project constraints. Read the rules of the repository itself."
    )
    for decision in records.decisions:
        if decision.decided_by == "human":
            ref = shown_ref(f"decision:{decision.id}")
            yield Entry(
                f"`{ref}` is decided, with status `{decision.status}`. See Linked decisions."
            )
    if task.status == "blocked":
        yield Entry(f"`{shown_ref(records.ref)}` is marked blocked in its record.")
    for id_ in dict.fromkeys(task.depends_on):
        yield _dependency(records, id_)
    if not task.depends_on:
        yield Entry(f"Not recorded in `{shown_ref(records.ref)}`: dependencies.")
    milestone = records.index.milestone(task.project, task.milestone or "")
    if milestone is not None:
        name, day = shown_ref(f"milestone:{task.project}/{milestone.id}"), milestone.target_date
        said = f"`{name}` has the target date {day}." if day else f"`{name}` has no target date."
        yield Entry(said)
    for number, target in enumerate(task.targets, 1):
        yield _said(records.ref, f"code target {number}, not checked", str(target), "ref")
    if not task.targets:
        yield Entry(f"Not recorded in `{shown_ref(records.ref)}`: code targets.")
    for feature in records.features:
        yield from _architecture(feature)


def _architecture(feature: Feature) -> Iterator[Entry]:
    ref, outside = feature_ref(feature), 0
    for number, link in enumerate(feature.architecture, 1):
        if link.ref.project not in (None, feature.project):
            outside += 1
            continue
        what = f"architecture link {number}, relation `{link.relation}`, not checked"
        yield _said(ref, what, str(link.ref), "ref")
    if not feature.architecture:
        yield Entry(f"Not recorded in `{shown_ref(ref)}`: architecture links.")
    if outside:
        yield Entry(
            f"`{shown_ref(ref)}` has links to other projects that are not shown: {outside}."
        )


def _inputs(records: TaskRecords) -> Iterator[Entry]:
    states = dict(records.index.source.inputs)
    names = {
        "recorded": "Evidence input read",
        "missing": "Evidence input not supplied",
        "invalid": "Evidence input that could not be read",
    }
    for status, words in names.items():
        found = [label for label in EVIDENCE_INPUTS if states.get(label, "missing") == status]
        if found:
            yield Entry(f"{words}: {', '.join(found)}.")
    if head := records.index.source.head:
        yield Entry(f"Repository revision read: `{head}`.")


def evidence(records: TaskRecords) -> Iterator[Entry]:
    task, progress = records.task, records.index.progress[records.key]
    ref = shown_ref(records.ref)
    yield Entry(
        f"`{ref}` has the stored status `{task.status}` and derived state `{progress.state}`."
    )
    unverified = []
    for rung in fields(progress.evidence):
        if rung.name == "generated":
            continue  # agent reports prove nothing, and only Planning can read them
        refs = getattr(progress.evidence, rung.name)
        if isinstance(refs, str):
            unverified.append(rung.name)
        elif rung.name != "accepted":
            more = len(refs) - _MAX_REFS
            note = f", first {_MAX_REFS} of {len(refs)}" if more > 0 else ""
            label = f"Recorded evidence for `{ref}`, {rung.name}{note}"
            yield Entry(label, ", ".join(refs[:_MAX_REFS]), "ref")
    if unverified:
        yield Entry(f"`unverified` for `{ref}`: {', '.join(unverified)}.")
    if task.accepted_by and task.accepted_on:
        yield Entry(f"`{ref}` records acceptance by a person on {task.accepted_on.isoformat()}.")
    for feature in records.features:
        if feature.accepted_by and feature.accepted_on:
            name, day = shown_ref(feature_ref(feature)), feature.accepted_on.isoformat()
            yield Entry(f"`{name}` records acceptance by a person on {day}.")
    for number, item in enumerate(task.evidence, 1):
        what = f"evidence entry {number} of kind `{item.kind}`, as written in the record"
        yield _said(records.ref, f"{what} and not checked", item.ref)
    yield Entry("Generated reports are not read for this pack. Planning lists recorded ones.")
    yield from _inputs(records)


def open_questions(records: TaskRecords) -> Iterator[Entry]:
    empty = True
    for decision in records.decisions:
        if decision.status in ("proposed", "postponed"):
            empty = False
            again = (
                f", to revisit on {decision.revisit_on.isoformat()}" if decision.revisit_on else ""
            )
            ref = shown_ref(f"decision:{decision.id}")
            yield Entry(
                f"`{ref}` is open, with status `{decision.status}`{again}. See Linked decisions."
            )
    for feature in records.features:
        for number, text in enumerate(feature.research_questions, 1):
            empty = False
            yield _said(feature_ref(feature), f"research question {number}", text)
    for id_ in dict.fromkeys(ref.id for ref, _ in _citations(records).values()):
        research = records.index.ws.get_research(id_)
        for number, text in enumerate(research.unresolved if research else (), 1):
            empty = False
            what = f"unresolved point {number}, {_review(research)}"
            yield _said(Ref("research", id_), what, text)
    if empty:
        yield Entry("No open question is recorded for this task, its features or its decisions.")


SECTIONS = (
    ("Goal", goal),
    ("Acceptance items", acceptance),
    ("Linked decisions", decisions),
    ("Cited research", cited_research),
    ("Constraints", constraints),
    ("Evidence so far", evidence),
    ("Open questions", open_questions),
)
