"""Map Spec Kit feature folders (``specs/<name>/spec.md`` and ``tasks.md``)."""

import re

from etat_major.plan_fields import (
    Notes,
    ProposedFeature,
    Row,
    draft_tasks,
    feature_title,
    skip_files,
    take_acceptance,
    text_refusal,
    usable_folder,
)
from etat_major.plan_markdown import Block, Section, follows_label, full_text, one_line, use
from etat_major.plan_private import WITHHELD, announces_value
from etat_major.plan_source import PlanFolder

ROOT = "specs"
# The id must end at a colon or a space, outside its own emphasis. Otherwise FR-001.1 would be
# imported as FR-001 and a bare SC-010 as SC-01.
_RULE = re.compile(
    r"(\*{0,2})((?:N?FR|SC)(?:-[A-Za-z0-9]{1,16}){1,3})(?::\1:?|\1:|\1(?=\s))(?!\*)\s*+(?=.*\w)(.+)"
)
_RULE_START = re.compile(r"\*{0,2}(?:N?FR|SC)-")
_RULE_PARENTS = ("requirements", "success criteria")
_STORY = re.compile(r"User Story ([0-9]{1,4})\b(?!\.[0-9])", re.IGNORECASE)
_GIVEN = re.compile(r"\*{0,2}Given\b", re.IGNORECASE)
_LABEL = re.compile(r"\*\*([^*\n]{1,60}?):?\*\*:?[ \t]*")


def folders(plan: PlanFolder, notes: Notes) -> list[str]:
    """List the feature folders and note everything else at the plan's top level."""
    if ".specify" in plan.entries("."):
        notes.add(".specify", "Spec Kit setup, including any constitution")
    names = []
    for name, kind in plan.entries(ROOT).items():
        rel = f"{ROOT}/{name}"
        if kind == "dir":
            names.append(name)
        elif kind == "file":
            notes.add(rel, "not a feature folder")
        else:
            raise plan.error(rel, "expected a regular file or folder, not a link")
    return names


def _header(feature: ProposedFeature, sections: list[Section], notes: Notes, rel: str) -> None:
    """Read the labelled lines under the title. Only Input has a field, `problem`."""
    title = next((s for s in sections if s.level == 1), None)
    for block in title.blocks if title else []:
        labels = [m for m in _LABEL.finditer(block.text) if _starts_line(block.text, m.start())]
        if block.kind != "text" or not labels or labels[0].start() != 0:
            continue
        use(block)
        ends = [m.start() for m in labels[1:]] + [len(block.text)]
        announced = block.after_label
        for label, end in zip(labels, ends, strict=True):
            after_label = announced
            announced = announces_value(block.text[label.start() : end])
            title = WITHHELD if after_label else label[1]
            line = block.line + block.text.count("\n", 0, label.start())
            value = one_line(block.text[label.end() : end])
            if label[1].casefold() != "input" or feature.problem:
                notes.add(rel, "no matching field", line=line, title=title)
                continue
            value = re.sub(r"^\"?User description:\s*", "", value, flags=re.IGNORECASE).strip('" ')
            reason = text_refusal(value, after_label)
            if reason:
                notes.add(rel, reason, line=line, title=title)
            else:
                feature.problem = value


def _starts_line(text: str, at: int) -> bool:
    return at == 0 or text[text.rfind("\n", 0, at) + 1 : at].strip() == ""


def _rules(sections: list[Section], notes: Notes, rel: str) -> list[Row]:
    """Requirements first, then success criteria, each in source order."""
    rows: dict[bool, list[Row]] = {False: [], True: []}
    for section in sections:
        if not any(p in s.title.casefold() for s in section.lineage() for p in _RULE_PARENTS):
            continue
        for block in section.blocks:
            text = full_text(block)
            if block.kind != "item" or not _RULE_START.match(text):
                continue
            use(block)
            match = _RULE.match(text)
            if match:
                row = (match[2], match[3], block.line, follows_label(block))
                rows[match[2].startswith("SC")].append(row)
            else:
                reason = "the requirement has no text or its id cannot be read"
                notes.add(rel, reason, line=block.line)
    return rows[False] + rows[True]


def _is_scenario_label(block: Block) -> bool:
    return one_line(block.text).strip("*: ").casefold() == "acceptance scenarios"


def _scenarios(sections: list[Section]) -> list[Row]:
    rows: list[Row] = []
    counts: dict[str, int] = {}
    for section in sections:
        story = next((m for s in section.lineage() if (m := _STORY.match(s.title))), None)
        blocks = []
        for block in section.blocks:
            blocks.append(block)
            if _is_scenario_label(block):
                block.used = True  # only the label, so anything else under it is still listed
                blocks += block.children
        for block in blocks if story else []:
            if block.kind == "item" and _GIVEN.match(block.text):
                counts[story[1]] = counts.get(story[1], 0) + 1
                item_id = f"US{story[1]}-{counts[story[1]]}"
                rows.append((item_id, full_text(block), block.line, follows_label(block)))
                use(block)
    return rows


def read_feature(plan: PlanFolder, name: str, notes: Notes) -> ProposedFeature | None:
    """Return one feature, or None with a note when the folder holds no usable spec."""
    folder = f"{ROOT}/{name}"
    if not usable_folder(folder, notes):
        return None
    files = plan.files(folder)
    spec, tasks = f"{folder}/spec.md", f"{folder}/tasks.md"
    if spec not in files:
        notes.add(folder, f"no spec.md ({len(files)} files)")
        return None
    sections = plan.sections(spec)
    feature = ProposedFeature(name, name, [spec])
    _header(feature, sections, notes, spec)
    take_acceptance(feature, notes, spec, _rules(sections, notes, spec) + _scenarios(sections))
    if not feature.acceptance:
        notes.add(spec, "no requirement, success criterion or acceptance scenario to import")
        skip_files([rel for rel in files if rel != spec], notes)
        return None
    feature.title = feature_title(name, sections, r"^Feature Specification:?\s*", notes, spec)
    notes.leftovers(spec, sections)
    if tasks in files:
        task_sections = plan.sections(tasks)
        feature.tasks = draft_tasks(name, task_sections, notes, tasks)
        notes.leftovers(tasks, task_sections)
    for rel in files:
        if rel not in (spec, tasks):
            notes.add(rel, "file with no matching record")
    return feature
