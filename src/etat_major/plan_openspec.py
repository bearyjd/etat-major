"""Map active OpenSpec changes (``openspec/changes/<name>/``)."""

import re

from etat_major.plan_fields import (
    UNSTORABLE_NAME,
    Notes,
    ProposedFeature,
    Row,
    draft_tasks,
    feature_title,
    find,
    leading_text,
    skip_files,
    take_acceptance,
    usable_folder,
)
from etat_major.plan_markdown import Section, follows_label, full_text, use
from etat_major.plan_source import PlanFolder, storable_path

ROOT = "openspec"
_CHANGES = f"{ROOT}/changes"
_TITLE = r"^(?:Change Proposal|Proposal|Change)(?::\s*|$)"
_DELTA = re.compile(r"(ADDED|MODIFIED|REMOVED) Requirements", re.IGNORECASE)
_REQUIREMENT = re.compile(r"Requirement:\s*(.+)", re.IGNORECASE)


def folders(plan: PlanFolder, notes: Notes) -> list[str]:
    """List the active changes and note the rest of the OpenSpec folder."""
    for name, kind in plan.entries(ROOT).items():
        rel = f"{ROOT}/{name}"
        if name == "specs" and kind == "dir":
            count = len(plan.entries(rel))
            notes.add(rel, f"{count} entries, which describe what exists and not planned work")
        elif name != "changes":
            notes.add(rel, "not part of a change")
    names = []
    for name, kind in plan.entries(_CHANGES).items():
        rel = f"{_CHANGES}/{name}"
        if name == "archive" and kind == "dir":
            notes.add(rel, f"{len(plan.entries(rel))} archived changes, which are finished work")
        elif kind == "dir":
            names.append(name)
        elif kind == "file":
            notes.add(rel, "not a change folder")
        else:
            raise plan.error(rel, "expected a regular file or folder, not a link")
    return names


def _requirements(sections: list[Section], start: int) -> list[Row]:
    """Return each requirement with its delta. The number is its place in the change."""
    rows = []
    for section in sections:
        name = _REQUIREMENT.match(section.title)
        delta = _DELTA.match(section.parent.title) if section.parent else None
        if not name or not delta:
            continue
        kind = delta[1].upper()
        blocks = [b for b in section.blocks if b.kind in ("text", "item")]
        body = " ".join(full_text(block) for block in blocks)
        for block in blocks:
            use(block)
        label = name[1] if kind == "ADDED" else f"{kind}: {name[1]}"
        text = f"{label}: {body}" if body else label
        after_label = section.after_label or any(follows_label(block) for block in blocks)
        rows.append((f"R{start + len(rows)}", text, section.line, after_label))
        section.kept = True
        # The record names the delta, so only extra words in that heading would be lost.
        section.parent.kept = delta[0] == section.parent.title
    return rows


def _take_specs(plan: PlanFolder, feature: ProposedFeature, specs: list[str], notes: Notes) -> None:
    number = 1
    for rel in specs:
        if not storable_path(rel):
            notes.add(rel, UNSTORABLE_NAME)
            continue
        sections = plan.sections(rel)
        rows = _requirements(sections, number)
        number += len(rows)
        before = len(feature.acceptance)
        take_acceptance(feature, notes, rel, rows)
        if len(feature.acceptance) > before:
            feature.sources.append(rel)
        notes.leftovers(rel, sections)


def read_feature(plan: PlanFolder, name: str, notes: Notes) -> ProposedFeature | None:
    """Return one change, or None with a note when it has no usable proposal."""
    folder = f"{_CHANGES}/{name}"
    if not usable_folder(folder, notes):
        return None
    files = plan.files(folder)
    proposal, tasks = f"{folder}/proposal.md", f"{folder}/tasks.md"
    if proposal not in files:
        notes.add(folder, f"no proposal.md ({len(files)} files)")
        return None
    sections = plan.sections(proposal)
    feature = ProposedFeature(name, name, [proposal])
    why, what = find(sections, "Why"), find(sections, "What Changes")
    feature.problem = leading_text(why, notes, proposal) if why else None
    feature.outcome = leading_text(what, notes, proposal) if what else None
    specs = [
        rel for rel in files if rel.startswith(f"{folder}/specs/") and rel.endswith("/spec.md")
    ]
    _take_specs(plan, feature, specs, notes)
    if not (feature.problem or feature.outcome or feature.acceptance):
        notes.add(proposal, "no Why, What Changes or requirement to import")
        skip_files([rel for rel in files if rel not in (proposal, *specs)], notes)
        return None
    feature.title = feature_title(name, sections, _TITLE, notes, proposal)
    notes.leftovers(proposal, sections)
    if tasks in files:
        task_sections = plan.sections(tasks)
        feature.tasks = draft_tasks(name, task_sections, notes, tasks)
        notes.leftovers(tasks, task_sections)
    for rel in files:
        if rel not in (proposal, tasks, *specs):
            notes.add(rel, "file with no matching record")
    return feature
