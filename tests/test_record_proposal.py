"""Propose changes to one task or feature as a patch; never as a write."""

import json
from pathlib import Path

import pytest

from etat_major.cli import main
from etat_major.frontmatter_edit import edit_frontmatter
from etat_major.record_proposal import record_revision
from etat_major.records import load_feature
from etat_major.taskfile import TaskFileError, parse_task, split_frontmatter


def _task_rev(workspace, name="0042"):
    return record_revision(parse_task(next((workspace / "tasks/netlens").glob(f"{name}-*.md"))))


def _feature_rev(workspace):
    return record_revision(load_feature(next((workspace / "features/netlens").glob("0031-*.md"))))


def _run(workspace, tmp_path, kind, record, base, changes, *, project="netlens"):
    path = tmp_path / "proposal.json"
    path.write_text(
        json.dumps(
            {
                "schema": "etat-major/record-proposal@1",
                "kind": kind,
                "record": record,
                "base": base,
                "set": changes,
            }
        )
    )
    return main(
        ["record", "propose", str(path), "--project", project, "--workspace", str(workspace)]
    )


def _snapshot(root):
    return {p: p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def test_task_acceptance_change_is_a_minimal_patch_and_writes_nothing(
    workspace_dir, tmp_path, capsys
):
    before = _snapshot(workspace_dir)
    changes = {"acceptance": ["Graph updates at least once per second", "Readable on a phone"]}
    assert _run(workspace_dir, tmp_path, "task", "0042", _task_rev(workspace_dir), changes) == 0
    patch = capsys.readouterr().out
    assert "+++ b/tasks/netlens/0042-show-latency.md" in patch
    assert "+  - Readable on a phone" in patch
    assert "id:" not in patch and "depends_on" not in patch
    assert _snapshot(workspace_dir) == before


def test_blockers_are_the_dependencies_and_a_stored_status(workspace_dir, tmp_path, capsys):
    changes = {"depends_on": ["0041"], "status": "blocked"}
    assert _run(workspace_dir, tmp_path, "task", "0042", _task_rev(workspace_dir), changes) == 0
    patch = capsys.readouterr().out
    assert "-status: ready" in patch and "+status: blocked" in patch


def test_feature_acceptance_can_be_replaced(workspace_dir, tmp_path, capsys):
    items = [{"id": "a1", "text": "Graph updates at least once per second."}]
    items.append({"id": "a3", "text": "Works on a phone."})
    assert (
        _run(
            workspace_dir,
            tmp_path,
            "feature",
            "0031",
            _feature_rev(workspace_dir),
            {"acceptance": items},
        )
        == 0
    )
    patch = capsys.readouterr().out
    assert "+++ b/features/netlens/0031-latency-graph.md" in patch and "Works on a phone." in patch


def test_a_changed_record_is_stale(workspace_dir, tmp_path, capsys):
    rev = _task_rev(workspace_dir)
    file = next((workspace_dir / "tasks/netlens").glob("0042-*.md"))
    file.write_text(file.read_text().replace("status: ready", "status: draft"))
    assert _run(workspace_dir, tmp_path, "task", "0042", rev, {"status": "blocked"}) == 1
    result = capsys.readouterr()
    assert not result.out and "stale" in result.err


@pytest.mark.parametrize(
    ("kind", "record", "changes", "message"),
    [
        ("task", "0042", {"status": "done"}, "draft, ready or blocked"),
        ("task", "0042", {"accepted_by": "me"}, "unsupported field"),
        ("task", "0042", {"title": "x"}, "unsupported field"),
        ("task", "0042", {"depends_on": ["0042"]}, "depend on itself"),
        ("task", "0042", {"depends_on": ["9999"]}, "does not resolve"),
        ("task", "0041", {"status": "blocked"}, "records human acceptance"),
        ("task", "0042", {"acceptance": ["Read /srv/private"]}, "sensitive content"),
        ("task", "0042", {"status": "ready"}, "does not change"),
        ("feature", "0031", {"depends_on": ["1"]}, "unsupported field"),
        ("feature", "0031", {"acceptance": [{"id": "a1"}]}, "acceptance entries"),
        ("task", "0099", {"status": "blocked"}, "does not resolve"),
    ],
)
def test_invalid_or_forbidden_proposals_are_usage_errors(
    workspace_dir, tmp_path, capsys, kind, record, changes, message
):
    rev = (
        _task_rev(workspace_dir, record)
        if kind == "task" and record in ("0041", "0042")
        else "0" * 16
    )
    assert _run(workspace_dir, tmp_path, kind, record, rev, changes) == 2
    result = capsys.readouterr()
    assert not result.out and message in result.err


def test_a_dependency_cycle_is_refused(workspace_dir, tmp_path, capsys):
    file = next((workspace_dir / "tasks/netlens").glob("0041-*.md"))
    file.write_text(
        file.read_text()
        .replace("status: done", "status: ready")
        .replace("accepted_by: maintainer\naccepted_on: 2026-11-21\n", "")
        .replace("milestone: m3\n", "milestone: m3\ndepends_on: [0042]\n")
    )
    assert (
        _run(
            workspace_dir,
            tmp_path,
            "task",
            "0042",
            _task_rev(workspace_dir),
            {"depends_on": ["0041"]},
        )
        == 2
    )
    assert "cycle" in capsys.readouterr().err


def test_an_accepted_feature_is_refused(workspace_dir, tmp_path, capsys):
    file = next((workspace_dir / "features/netlens").glob("0031-*.md"))
    file.write_text(
        file.read_text().replace(
            "status: planned\n", "status: planned\naccepted_by: m\naccepted_on: 2026-11-21\n"
        )
    )
    items = [{"id": "a1", "text": "x"}]
    assert (
        _run(
            workspace_dir,
            tmp_path,
            "feature",
            "0031",
            _feature_rev(workspace_dir),
            {"acceptance": items},
        )
        == 2
    )
    assert "human acceptance" in capsys.readouterr().err


def test_the_export_revisions_match_the_command(workspace_dir, capsys):
    assert (
        main(
            [
                "export",
                "planning",
                "--json",
                "--workspace",
                str(workspace_dir),
                "--project",
                "netlens",
            ]
        )
        == 0
    )
    roadmap = json.loads(capsys.readouterr().out)["roadmap"]
    tasks = {row["id"]: row["revision"] for row in roadmap["task_details"]}
    features = {row["id"]: row["revision"] for row in roadmap["feature_details"]}
    assert tasks["netlens/0042"] == _task_rev(workspace_dir)
    details = {row["id"]: row for row in roadmap["task_details"]}
    assert details["netlens/0042"]["depends_on"] == ["netlens/0041"]
    assert features["netlens/0031"] == _feature_rev(workspace_dir)


def test_the_editor_keeps_comments_and_other_lines_and_refuses_an_unsafe_rewrite():
    text = "---\nid: 7  # keep\ntags: [a, b]\nacceptance:\n  - one\nz: 1\n---\nbody\n"
    out = edit_frontmatter(text, Path("x.md"), {"acceptance": ["one", "two"], "extra": "v"})
    assert out == (
        "---\nid: 7  # keep\ntags: [a, b]\nacceptance:\n  - one\n  - two\n"
        "z: 1\nextra: v\n---\nbody\n"
    )
    assert edit_frontmatter(text, Path("x.md"), {"z": None}).count("z:") == 0
    with pytest.raises(TaskFileError):
        edit_frontmatter("no frontmatter\n", Path("x.md"), {"a": 1})


@pytest.mark.parametrize(
    "kind, changes",
    [
        (["task"], {"status": "blocked"}),
        ({"a": 1}, {"status": "blocked"}),
        ("task", {"depends_on": [["0041"]]}),
        ("task", {"depends_on": [{"id": "0041"}]}),
        ("task", {"depends_on": [41]}),
    ],
)
def test_wrong_json_types_are_usage_errors_not_crashes(
    workspace_dir, tmp_path, capsys, kind, changes
):
    assert _run(workspace_dir, tmp_path, kind, "0042", _task_rev(workspace_dir), changes) == 2
    result = capsys.readouterr()
    assert not result.out and "Traceback" not in result.err


def test_the_editor_keeps_a_column_zero_comment_after_a_replaced_block():
    text = "---\nid: 7\nacceptance:\n  - one\n# about z\nz: 1\n---\nbody\n"
    out = edit_frontmatter(text, Path("x.md"), {"acceptance": ["x"]})
    assert "# about z\nz: 1" in out and "  - x\n" in out
    nested = "---\nid: 7\nacceptance:\n  - one\n  # inner note\n  - two\nz: 1\n---\nbody\n"
    assert "inner note" not in edit_frontmatter(nested, Path("x.md"), {"acceptance": ["x"]})


def test_a_hostile_file_name_is_refused_before_a_patch_header(workspace_dir, tmp_path, capsys):
    tasks = workspace_dir / "tasks/netlens"
    source = next(tasks.glob("0042-*.md"))
    rev = _task_rev(workspace_dir)
    source.rename(tasks / "0042-a b.md")
    assert _run(workspace_dir, tmp_path, "task", "0042", rev, {"status": "blocked"}) == 2
    result = capsys.readouterr()
    assert not result.out and "file name" in result.err


def test_a_malformed_sibling_task_does_not_block_a_proposal(workspace_dir, tmp_path, capsys):
    (workspace_dir / "tasks/netlens/0099-broken.md").write_text("not a task\n")
    changes = {"status": "blocked"}
    assert _run(workspace_dir, tmp_path, "task", "0042", _task_rev(workspace_dir), changes) == 0
    assert "+status: blocked" in capsys.readouterr().out


_TASK_ITEM = "  - Graph updates at least once per second\n"
_FEATURE_ITEMS = (
    "  - id: a1\n    text: Graph updates at least once per second.\n"
    "  - id: a2\n    text: Graph is covered by an automated test.\n"
)
_NEW_ITEMS = {
    "task": ["New one"],
    "feature": [{"id": "n1", "text": "New one."}],
}


def _record_file(workspace, kind):
    return next(
        (workspace / f"{kind}s/netlens").glob("0042-*.md" if kind == "task" else "0031-*.md")
    )


def _rewrite(workspace, kind, old, new):
    file = _record_file(workspace, kind)
    text = file.read_text()
    assert old in text
    file.write_text(text.replace(old, new))


def _propose(workspace, tmp_path, kind, changes):
    rev = _task_rev(workspace) if kind == "task" else _feature_rev(workspace)
    return _run(workspace, tmp_path, kind, "0042" if kind == "task" else "0031", rev, changes)


def _stored_and_exported(workspace, capsys, kind, field):
    """Return the record's list and the list the planning export shows for it."""
    capsys.readouterr()
    args = ["export", "planning", "--json", "--project", "netlens", "--workspace", str(workspace)]
    assert main(args) == 0
    roadmap = json.loads(capsys.readouterr().out)["roadmap"]
    if kind == "feature":
        stored = [
            {"id": item.id, "text": item.text}
            for item in load_feature(_record_file(workspace, kind)).acceptance
        ]
        (row,) = (row for row in roadmap["feature_details"] if row["id"] == "netlens/0031")
        return stored, [{"id": item["id"], "text": item["text"]} for item in row["acceptance"]]
    task = parse_task(_record_file(workspace, kind))
    (row,) = (row for row in roadmap["task_details"] if row["id"] == "netlens/0042")
    if field == "depends_on":
        return sorted({f"netlens/{dep}" for dep in task.depends_on}), row["depends_on"]
    return list(task.acceptance), row["acceptance"]


@pytest.mark.parametrize(
    ("kind", "changes", "repeated"),
    [
        ("task", {"depends_on": ["0041"]}, {"depends_on": ["0041", "0041"]}),
        ("task", {"acceptance": ["Same", "Other"]}, {"acceptance": ["Same", "Same"]}),
        (
            "feature",
            {"acceptance": [{"id": "a1", "text": "One."}, {"id": "a2", "text": "Two."}]},
            {"acceptance": [{"id": "a1", "text": "One."}, {"id": "a1", "text": "Two."}]},
        ),
    ],
    ids=["depends_on", "task-acceptance", "feature-acceptance"],
)
def test_a_repeated_entry_is_a_usage_error(
    workspace_dir, tmp_path, capsys, kind, changes, repeated
):
    if "depends_on" in changes:
        _rewrite(workspace_dir, kind, "depends_on: [0041]\n", "")
    assert _propose(workspace_dir, tmp_path, kind, changes) == 0
    capsys.readouterr()
    assert _propose(workspace_dir, tmp_path, kind, repeated) == 2
    result = capsys.readouterr()
    (field,) = repeated
    assert not result.out and f"set.{field}" in result.err and "duplicate entry" in result.err
    # A value that is not a list is refused for what it is, not as a repeat.
    assert _propose(workspace_dir, tmp_path, kind, {field: "aa"}) == 2
    assert "duplicate" not in capsys.readouterr().err


def _task_items(count):
    return "".join(f"  - Item {index}\n" for index in range(count))


def _feature_items(count):
    return "".join(f"  - id: i{index}\n    text: Item {index}.\n" for index in range(count))


def _ids(*ids):
    return "depends_on: [" + ", ".join(f'"{id_}"' for id_ in ids) + "]\n"


@pytest.mark.parametrize(
    ("kind", "field", "old", "whole", "partly", "reason"),
    [
        ("task", "acceptance", _TASK_ITEM, _task_items(20), _task_items(21), "more than 20"),
        ("task", "acceptance", _TASK_ITEM, f"  - {'x' * 256}\n", f"  - {'x' * 257}\n", "as stored"),
        (
            "task",
            "acceptance",
            _TASK_ITEM,
            "  - The health route returns 200\n",
            "  - GET /health returns 200\n",
            "as stored",
        ),
        (
            "task",
            "depends_on",
            "depends_on: [0041]\n",
            _ids(*["0041"] * 21),
            _ids(*(f"{index:04}" for index in range(41, 62))),
            "more than 20",
        ),
        (
            "task",
            "depends_on",
            "depends_on: [0041]\n",
            _ids("0041", "1" * 120),
            _ids("0041", "1" * 121),
            "too long",
        ),
        (
            "feature",
            "acceptance",
            _FEATURE_ITEMS,
            _feature_items(20),
            _feature_items(21),
            "more than 20",
        ),
        (
            "feature",
            "acceptance",
            _FEATURE_ITEMS,
            f"  - id: a1\n    text: {'x' * 256}\n",
            f"  - id: a1\n    text: {'x' * 257}\n",
            "as stored",
        ),
        (
            "feature",
            "acceptance",
            _FEATURE_ITEMS,
            f"  - id: {'i' * 128}\n    text: One.\n",
            f"  - id: {'i' * 129}\n    text: One.\n",
            "as stored",
        ),
    ],
    ids=[
        "task-acceptance-count",
        "task-acceptance-length",
        "task-acceptance-redacted",
        "task-depends_on-count",
        "task-depends_on-id-length",
        "feature-acceptance-count",
        "feature-acceptance-length",
        "feature-acceptance-id-length",
    ],
)
def test_a_list_is_replaced_only_when_the_export_shows_all_of_it(
    workspace_dir, tmp_path, capsys, kind, field, old, whole, partly, reason
):
    changes = {field: ["0041"] if field == "depends_on" else _NEW_ITEMS[kind]}
    _rewrite(workspace_dir, kind, old, whole)
    stored, exported = _stored_and_exported(workspace_dir, capsys, kind, field)
    assert exported == stored
    assert _propose(workspace_dir, tmp_path, kind, changes) == 0
    assert capsys.readouterr().out

    _rewrite(workspace_dir, kind, whole, partly)
    stored, exported = _stored_and_exported(workspace_dir, capsys, kind, field)
    assert exported != stored
    assert _propose(workspace_dir, tmp_path, kind, changes) == 2
    result = capsys.readouterr()
    assert not result.out and f"set.{field}" in result.err
    assert reason in result.err and "edit the file in Git instead" in result.err
    if kind == "task":
        # The rest of the record can still change.
        assert _propose(workspace_dir, tmp_path, kind, {"status": "blocked"}) == 0


@pytest.mark.parametrize("kind", ["task", "feature"])
def test_the_record_is_read_once_and_the_patch_rests_on_that_text(
    workspace_dir, tmp_path, capsys, monkeypatch, kind
):
    from etat_major import record_proposal, taskfile

    file = _record_file(workspace_dir, kind)
    original = file.read_text()
    rev = _task_rev(workspace_dir) if kind == "task" else _feature_rev(workspace_dir)
    real = taskfile.read_text
    reads = []

    def reader(path, *args, **kwargs):
        text = real(path, *args, **kwargs)
        if Path(path).name == file.name:
            reads.append(1)
            # Another writer changes the record right after it is read.
            file.write_text(text.replace("acceptance:", "acceptance:\n  - Intruder", 1))
        return text

    monkeypatch.setattr(record_proposal, "read_text", reader)
    monkeypatch.setattr(taskfile, "read_text", reader)
    record = "0042" if kind == "task" else "0031"
    assert _run(workspace_dir, tmp_path, kind, record, rev, {"acceptance": _NEW_ITEMS[kind]}) == 0
    patch = capsys.readouterr().out
    assert len(reads) == 1
    assert "Intruder" not in patch
    removed = [
        line[1:] for line in patch.splitlines() if line.startswith("-") and line[:3] != "---"
    ]
    assert removed and all(line + "\n" in original for line in removed)


def test_accents_are_readable_and_unclear_characters_stay_escaped(workspace_dir, tmp_path, capsys):
    entries = [
        "Latence visible à l'état — prêt",
        "Latence visible\u00a0: prête\u202f?",
        "Same",
        "Same\u00a0",
        "Sa\u034fme",
        "e\u0301te\u0301",
    ]
    assert _propose(workspace_dir, tmp_path, "task", {"acceptance": entries}) == 0
    added = [line[1:] for line in capsys.readouterr().out.splitlines() if line.startswith("+ ")]
    assert added == [
        "  - Latence visible à l'état — prêt",
        '  - "Latence visible\\_: prête\\u202F?"',
        "  - Same",
        '  - "Same\\_"',
        '  - "Sa\\u034Fme"',
        '  - "e\\u0301te\\u0301"',
    ]
    block = "---\nacceptance:\n" + "\n".join(added) + "\n---\n"
    file = _record_file(workspace_dir, "task")
    assert split_frontmatter(block, file)[0]["acceptance"] == entries
