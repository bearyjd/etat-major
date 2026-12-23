"""Turn a person's grouping and linking of requests into one patch for Git review.

A proposal names duplicates (each gets `same_as`) and the requests to add to one feature's
`research` list. Only what it names changes: nothing is matched, grouped or linked by
text. Nothing is written. The patch is made from the files as they are now, so `git apply`
refuses it if those lines change afterwards.
"""

from pathlib import Path

from etat_major.frontmatter_edit import edit_frontmatter
from etat_major.localfiles import open_directory, read_text
from etat_major.proposal_input import edit_patch, object_list, read_proposal
from etat_major.record_proposal import _find as find_record
from etat_major.records import Finding, ResearchArtifact
from etat_major.refs import Ref, RefError, parse_ref
from etat_major.research_brief import _contains_sensitive
from etat_major.research_review import _find as find_research
from etat_major.taskfile import TaskFileError, split_frontmatter
from etat_major.workspace import load_workspace

SCHEMA = "etat-major/request-proposal@1"
# Research ID to (file name, file text, record), so each record is read once.
Records = dict[str, tuple[str, str, ResearchArtifact]]


def _ref(path: Path, field: str, value: object, kind: str) -> Ref:
    try:
        ref = parse_ref(value) if isinstance(value, str) else None
    except RefError:
        ref = None
    if ref is None or ref.kind != kind or (kind == "research" and not ref.fragment):
        shape = "research:<id>#<finding>" if kind == "research" else "feature:<project>/<id>"
        raise TaskFileError(path, field, f"expected {shape}")
    return ref


def _refs(path: Path, field: str, value: object) -> list[Ref]:
    if not isinstance(value, list) or not 1 <= len(value) <= 20:
        raise TaskFileError(path, field, "expected 1 to 20 request references")
    refs = [_ref(path, field, item, "research") for item in value]
    if len(set(refs)) != len(refs):
        raise TaskFileError(path, field, "a request is listed twice")
    return refs


def _request(path: Path, field: str, workspace: Path, records: Records, ref: Ref) -> Finding:
    """Return the named request finding."""
    if ref.id not in records:
        records[ref.id] = find_research(workspace, ref.id, path)
    record = records[ref.id][2]
    finding = next((f for f in record.findings if f.id == ref.fragment), None)
    if finding is None or finding.request is None:
        raise TaskFileError(path, field, "a reference does not name an imported request")
    if record.status == "superseded":
        raise TaskFileError(path, field, "a superseded record cannot be changed or linked")
    return finding


def _has_members(workspace: Path, refs: set[str]) -> bool:
    """Whether any loadable record already names one of these as its `same_as`."""
    return any(
        f.request is not None and f.request.same_as in refs
        for record in load_workspace(workspace).research
        for f in record.findings
    )


def _grouped(path: Path, workspace: Path, records: Records, value: object) -> dict[Ref, Ref]:
    """Return {duplicate: the request it repeats}. Groups stay one level deep."""
    groups = object_list(path, "duplicates", value, {"same_as", "requests"})
    wanted: dict[Ref, Ref] = {}
    targets: set[Ref] = set()
    for index, group in enumerate(groups):
        field = f"duplicates.{index}"
        target = _ref(path, field, group["same_as"], "research")
        if _request(path, field, workspace, records, target).request.same_as:
            raise TaskFileError(path, field, "same_as must name a request that is not a duplicate")
        targets.add(target)
        for member in _refs(path, field, group["requests"]):
            finding = _request(path, field, workspace, records, member)
            if member == target or member in wanted:
                raise TaskFileError(path, field, "a request cannot be grouped twice")
            if finding.request.same_as:
                raise TaskFileError(path, field, "already grouped; edit the file in Git instead")
            wanted[member] = target
    if targets & wanted.keys() or _has_members(workspace, set(map(str, wanted))):
        raise TaskFileError(path, "duplicates", "a request with duplicates cannot become one")
    return wanted


def _require_plain_newlines(workspace: Path, directory: Path, name: str, path: Path) -> None:
    """Refuse a file whose raw bytes a patch cannot describe (CRLF or no final newline)."""
    try:
        with open_directory(workspace / directory) as fd:
            raw = read_text(Path(name), 1, dir_fd=fd, normalize_newlines=False)
    except (OSError, ValueError):
        raise TaskFileError(path, directory.parts[0], "cannot read the record") from None
    if "\r" in raw or not raw.endswith("\n"):
        raise TaskFileError(
            path,
            directory.parts[0],
            "a record needs LF line endings and a final newline before a patch can describe it",
        )


def _research_patches(path: Path, workspace: Path, records: Records, wanted: dict) -> list[str]:
    patches = []
    for record_id in sorted({member.id for member in wanted}):
        name, text, _record = records[record_id]
        _require_plain_newlines(workspace, Path("research"), name, path)
        findings = [dict(f) for f in split_frontmatter(text, path)[0]["findings"]]
        for finding in findings:
            target = wanted.get(Ref("research", record_id, fragment=str(finding["id"])))
            if target is not None:
                finding["request"] = {**finding["request"], "same_as": str(target)}
        after = edit_frontmatter(text, path, {"findings": findings})
        patches.append(edit_patch(f"research/{name}", text, after))
    return patches


def _link_patch(path: Path, workspace: Path, records: Records, value: object) -> str:
    if not isinstance(value, dict) or value.keys() != {"feature", "requests"}:
        raise TaskFileError(path, "link", "expected feature and requests")
    feature = _ref(path, "link.feature", value["feature"], "feature")
    refs = _refs(path, "link.requests", value["requests"])
    for ref in refs:
        _request(path, "link.requests", workspace, records, ref)
    if feature.project == "drafts" or _contains_sensitive(feature.project):
        raise TaskFileError(path, "link.feature", "expected a safe project identifier")
    name, text, current, _ = find_record(workspace, "feature", feature.project, feature.id, path)
    if current.accepted_by is not None:
        raise TaskFileError(path, "link.feature", "an accepted feature records human acceptance")
    linked = {(r.id, r.fragment) for r in current.research}
    new = [str(r) for r in refs if not {(r.id, r.fragment), (r.id, None)} & linked]
    if not new:
        raise TaskFileError(path, "link.requests", "the feature already lists these requests")
    directory = Path("features") / feature.project
    _require_plain_newlines(workspace, directory, name, path)
    existing = split_frontmatter(text, path)[0].get("research") or []
    after = edit_frontmatter(text, path, {"research": [*existing, *new]})
    return edit_patch(f"features/{feature.project}/{name}", text, after)


def request_links_patch(path: Path, workspace: Path) -> str:
    """Return one patch for the groups and the link, or raise without writing anything."""
    data = read_proposal(path, SCHEMA, {"schema"}, {"duplicates", "link"})
    if not data.keys() & {"duplicates", "link"}:
        raise TaskFileError(path, "json", "expected duplicates, link or both")
    records: Records = {}
    patches = []
    if "duplicates" in data:
        wanted = _grouped(path, workspace, records, data["duplicates"])
        patches = _research_patches(path, workspace, records, wanted)
    if "link" in data:
        patches.append(_link_patch(path, workspace, records, data["link"]))
    return "".join(patches)
