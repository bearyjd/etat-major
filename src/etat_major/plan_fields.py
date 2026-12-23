"""Shared field mapping for plan imports: what a source block becomes, and what is left.

A tick in the source is an agent's or author's claim, never evidence, so it changes no
status. Whatever no field takes becomes a note the command prints.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass, field

from etat_major.plan_markdown import Block, Section, flat, follows_label, full_text, one_line, use
from etat_major.plan_private import WITHHELD, announces_value, is_private, shown_path, shown_text
from etat_major.plan_source import MAX_TEXT, refusal, storable_path
from etat_major.roadmap_preview import _MAX_RECORDS

MAX_ITEMS = _MAX_RECORDS
UNSTORABLE_NAME = (
    "the name has characters a source path cannot keep, or looks like a host or credential"
)
Row = tuple[str, str, int, bool]  # id, text, line and whether it follows a credential label
_SPLIT = "it is or follows a credential label"
_SEPARATOR = re.compile(r"[:=]|\bis\b", re.IGNORECASE)
_SENTENCE_END = (".", ":", ";", "!", "?")


@dataclass(frozen=True)
class DraftTask:
    title: str
    items: tuple[str, ...]
    source: str
    lines: tuple[int, int]
    ticked: int


@dataclass
class ProposedFeature:
    """One Spec Kit feature folder or OpenSpec change, before it has an id."""

    name: str
    title: str
    sources: list[str] = field(default_factory=list)
    problem: str | None = None
    outcome: str | None = None
    acceptance: list[tuple[str, str]] = field(default_factory=list)
    tasks: list[DraftTask] = field(default_factory=list)


class Notes:
    """What the import does not carry over, in source order."""

    def __init__(self) -> None:
        self.lines: list[str] = []

    def add(self, rel: str, reason: str, *, line: int | None = None, title: str = "") -> None:
        # The heading comes from the source, so a path or credential in it is not repeated.
        where = shown_path(rel, limit=300) + (f":{line}" if line else "")
        shown = f'"{shown_text(title, limit=120)}": ' if title else ""
        self.lines.append(f"{where}: {shown}{reason}")

    def leftovers(self, rel: str, sections: list[Section]) -> None:
        """List every heading no record holds, and every section with content left."""
        if len(sections) == 1 and not sections[0].blocks:
            self.add(rel, "the file is empty")
        for section in sections:
            left = sum(not block.used for block in flat(section.blocks))
            title = section.title or ("empty heading" if section.level else "text before a heading")
            title = WITHHELD if section.after_label else title
            if left:
                count = f"{left} block{'s' if left > 1 else ''} with no matching field"
                self.add(rel, count, line=section.line, title=title)
            elif section.level and not section.kept:
                self.add(rel, "heading not kept", line=section.line, title=title)


def skip_files(files: list[str], notes: Notes) -> None:
    """List the files left unread when a folder's main file has nothing to import."""
    for rel in files:
        notes.add(rel, "not read, because its folder was skipped")


def find(sections: list[Section], title: str) -> Section | None:
    return next((s for s in sections if s.title.casefold() == title.casefold()), None)


def text_refusal(text: str, after_label: bool, *, file_names: bool = True) -> str | None:
    """Say why text cannot be stored, also when it is one half of a split credential."""
    if after_label or announces_value(text):
        return _SPLIT
    return refusal(text, file_names=file_names)


def take_acceptance(feature: ProposedFeature, notes: Notes, rel: str, rows: list[Row]) -> None:
    """Keep the first 20 storable rows, and list the others."""
    for item_id, text, line, after_label in rows:
        reason = text_refusal(text, after_label)
        if any(item_id == kept for kept, _ in feature.acceptance):
            reason = "the id is repeated"
        elif reason is None and len(feature.acceptance) >= MAX_ITEMS:
            reason = f"over the {MAX_ITEMS}-item limit"
        if reason:
            notes.add(rel, f"{item_id}: {reason}", line=line)
        else:
            feature.acceptance.append((item_id, text))


def _carry_labels(blocks: list[Block], announced: bool = False, left_out: bool = False) -> bool:
    """Carry a label past the checkbox items a field leaves out, to the next text it keeps.

    Everything under a checkbox item is left out with it, and a label may stand there too.
    Returns whether a label still waits for its value.
    """
    for block in blocks:
        skipped = left_out or block.checkbox is not None
        if skipped:
            announced = announced or block.after_label or announces_value(block.text)
        elif block.text.strip():
            block.after_label = block.after_label or announced
            announced = announces_value(block.text)
        announced = _carry_labels(block.children, announced, skipped)
    return announced


def _joined(before: str, text: str) -> str:
    mark = " " if before.endswith(_SENTENCE_END) else "; "
    return before + mark + text if before else text


def _refused_label(before: str, text: str) -> str:
    """Return the text to check later blocks against, after ``text`` was left out of a field.

    `db password` may be left out because it follows a label, and still be the label of a
    later `= value`. ``before`` is the earlier text like that, or else the field so far.
    """
    if announces_value(text) or refusal(text):
        # The credential in it is over, but its last words may be a label of their own.
        before, text = "", _SEPARATOR.split(text)[-1][-MAX_TEXT:].strip()
    label = is_private(_joined(text, "= x"))
    if not label and not is_private(_joined(_joined("token", text), "x")):
        return ""  # neither a label nor a separator alone, so the longer text is not read
    whole = _joined(before, text)
    if is_private(whole):
        return ""
    if label:
        return text  # without the text before it, so this stays short
    return whole if is_private(_joined(whole, "x")) else ""


def leading_text(section: Section, notes: Notes, rel: str) -> str | None:
    """Join a section's own paragraphs and bullets while they fit in one field."""
    joined = waiting = ""
    full = announced = False
    _carry_labels(section.blocks)
    for block in section.blocks:
        if block.kind not in ("text", "item") or block.checkbox:
            continue
        text = full_text(block)
        candidate = _joined(joined, text)
        # Joining an item with its sub-items can form a label that no single block holds.
        reason = text_refusal(text, announced or follows_label(block))
        announced = announces_value(text) if text else announced
        if reason is None and (full or len(candidate) > MAX_TEXT):
            full, reason = True, f"it does not fit in {MAX_TEXT} characters with the text before it"
        reason = reason or refusal(candidate)
        if reason is None and waiting:
            after = _joined(waiting, text)
            # A block of only `=` or `is` leaves the value to the block after it.
            split = is_private(after) or is_private(_joined(after, "x"))
            reason = _SPLIT if split else None
        if reason and text and not full:
            waiting = _refused_label(waiting or joined, text) or waiting
        use(block)
        if reason:
            notes.add(rel, f"text: {reason}", line=block.line, title=section.title)
        else:
            joined = candidate
    section.kept = bool(joined)
    return joined or None


def _group(section: Section) -> Section:
    """The outermost heading below the document title, so a phase is one group."""
    return next((s for s in reversed(section.lineage()) if s.level >= 2), section)


def _grouped(sections: list[Section]) -> Iterator[tuple[Section, list[Block]]]:
    groups: dict[int, tuple[Section, list[Block]]] = {}
    for section in sections:
        boxes = [block for block in flat(section.blocks) if block.checkbox]
        if boxes:
            group = _group(section)
            groups.setdefault(id(group), (group, []))[1].extend(boxes)
    yield from groups.values()


def _group_items(boxes: list[Block], notes: Notes, rel: str) -> list[tuple[str, Block]]:
    items: dict[str, Block] = {}
    for box in boxes:
        text = full_text(box, own=box.checkbox[1])
        reason = text_refusal(text, follows_label(box))
        reason = "the group repeats it" if text in items else reason
        use(box)
        if reason:
            notes.add(rel, f"task item: {reason}", line=box.line)
        else:
            items[text] = box
            if box.checkbox[0] not in ("", "x", "X"):
                notes.add(rel, "checkbox mark not kept", line=box.line, title=box.checkbox[0])
    return list(items.items())


def _task_title(name: str, group: Section, number: int, notes: Notes, rel: str) -> str:
    """Join the folder name and the heading, or leave out a heading the check refuses.

    `add-api-key: Phase 1` reads as a key, and so would a real one after that name.
    """
    words = re.sub(r"[-_.]+", " ", name).strip()
    shown = words if refusal(name) else name
    if group.title:
        # Spaces must not hide a label that the folder name itself ends in.
        title = f"{name if announces_value(f'{name}:') else shown}: {group.title}"
        reason = text_refusal(title, group.after_label)
        if reason is None and len(title) <= MAX_TEXT - 20:
            return title
        notes.add(rel, f"group title: {reason or 'it is too long'}", line=group.line)
        group.after_label = bool(reason)  # if it is listed again, it is not printed
    titles = (f"{shown}: Tasks", f"Tasks for {shown}, group {number}")
    return next((t for t in titles if refusal(t) is None), f"Imported tasks, group {number}")


def draft_tasks(name: str, sections: list[Section], notes: Notes, rel: str) -> list[DraftTask]:
    """Turn each headed group of checkboxes into draft tasks of at most 20 items."""
    tasks = []
    for place, (group, boxes) in enumerate(_grouped(sections), 1):
        title = _task_title(name, group, place, notes, rel)
        items = _group_items(boxes, notes, rel)
        group.kept = bool(items)
        parts = [items[at : at + MAX_ITEMS] for at in range(0, len(items), MAX_ITEMS)]
        for number, part in enumerate(parts, 1):
            suffix = f" ({number} of {len(parts)})" if len(parts) > 1 else ""
            tasks.append(
                DraftTask(
                    title + suffix,
                    tuple(text for text, _ in part),
                    rel,
                    (part[0][1].line, part[-1][1].line),
                    sum(box.checkbox[0] in ("x", "X") for _, box in part),
                )
            )
    return tasks


def usable_folder(rel: str, notes: Notes) -> bool:
    if storable_path(rel):
        return True
    notes.add(rel, UNSTORABLE_NAME)
    return False


def _folder_title(name: str, notes: Notes, rel: str) -> str:
    """Return the folder name, or a readable form of it that a research brief accepts."""
    if refusal(name, file_names=False) is None:
        return name
    words = re.sub(r"[-_.]+", " ", name).strip()
    title = "Imported feature" if refusal(words, file_names=False) else words
    notes.add(rel, f'folder name: a research brief would refuse it, so the title is "{title}"')
    return title


def feature_title(name: str, sections: list[Section], prefix: str, notes: Notes, rel: str) -> str:
    """Take the document heading without its template prefix, else the folder name.

    A project's research brief holds every title and is refused whole over one of them, so
    a title gets the brief's own check, which also refuses file names.
    """
    heading = next((s for s in sections if s.level == 1), None)
    if heading is None:
        return _folder_title(name, notes, rel)
    heading.kept = True
    title = one_line(re.sub(prefix, "", heading.title, flags=re.IGNORECASE))
    if not title:
        return _folder_title(name, notes, rel)
    reason = text_refusal(title, heading.after_label, file_names=False)
    if reason:
        notes.add(rel, f"title: {reason}", line=heading.line)
        return _folder_title(name, notes, rel)
    return title
