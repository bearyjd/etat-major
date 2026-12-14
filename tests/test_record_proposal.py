"""Propose changes to one task or feature as a patch; never as a write."""

import json
from pathlib import Path

import pytest

from etat_major.cli import main
from etat_major.frontmatter_edit import edit_frontmatter
from etat_major.record_proposal import record_revision
from etat_major.records import load_feature
from etat_major.taskfile import TaskFileError, parse_task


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


@pytest.mark.parametrize(
    ("kind", "record", "changes", "fragments"),
    [
        ("task", "0042", {"depends_on": ["0041", "0041"]}, ("set.depends_on", "duplicate")),
        ("task", "0042", {"acceptance": ["Same", "Same"]}, ("set.acceptance", "duplicate")),
        (
            "feature",
            "0031",
            {"acceptance": [{"id": "a1", "text": "One."}, {"id": "a1", "text": "Two."}]},
            ("set.acceptance", "duplicate"),
        ),
    ],
)
def test_duplicate_entries_are_usage_errors(
    workspace_dir, tmp_path, capsys, kind, record, changes, fragments
):
    rev = _task_rev(workspace_dir) if kind == "task" else _feature_rev(workspace_dir)
    assert _run(workspace_dir, tmp_path, kind, record, rev, changes) == 2
    result = capsys.readouterr()
    assert not result.out and all(f in result.err for f in fragments)


def test_a_feature_proposal_with_distinct_ids_is_accepted(workspace_dir, tmp_path, capsys):
    items = [{"id": "a1", "text": "One."}, {"id": "a2", "text": "Two."}]
    changes = {"acceptance": items}
    assert (
        _run(workspace_dir, tmp_path, "feature", "0031", _feature_rev(workspace_dir), changes) == 0
    )


def _long_task(workspace, count, field):
    file = next((workspace / "tasks/netlens").glob("0042-*.md"))
    text = file.read_text()
    if field == "acceptance":
        items = "".join(f"  - Item {i}\n" for i in range(count))
        text = text.replace("  - Graph updates at least once per second\n", items)
    else:
        text = text.replace("depends_on: [0041]", f"depends_on: [{', '.join(['0041'] * count)}]")
    file.write_text(text)


@pytest.mark.parametrize(
    ("field", "value"), [("acceptance", ["One", "Two"]), ("depends_on", ["0041"])]
)
def test_lists_the_export_cuts_off_are_not_replaced(workspace_dir, tmp_path, capsys, field, value):
    _long_task(workspace_dir, 21, field)
    rev = _task_rev(workspace_dir)
    assert _run(workspace_dir, tmp_path, "task", "0042", rev, {field: value}) == 2
    result = capsys.readouterr()
    assert not result.out and f"set.{field}" in result.err and "edit the file in Git" in result.err


def test_a_long_list_is_fine_when_the_proposal_leaves_it_alone(workspace_dir, tmp_path, capsys):
    _long_task(workspace_dir, 21, "acceptance")
    assert (
        _run(
            workspace_dir, tmp_path, "task", "0042", _task_rev(workspace_dir), {"status": "blocked"}
        )
        == 0
    )


def test_exactly_twenty_entries_can_be_replaced(workspace_dir, tmp_path, capsys):
    _long_task(workspace_dir, 20, "acceptance")
    rev = _task_rev(workspace_dir)
    assert _run(workspace_dir, tmp_path, "task", "0042", rev, {"acceptance": ["One", "Two"]}) == 0


@pytest.mark.parametrize("kind", ["task", "feature"])
def test_the_record_is_read_once_and_the_patch_rests_on_that_text(
    workspace_dir, tmp_path, capsys, monkeypatch, kind
):
    from etat_major import record_proposal, taskfile

    directory = workspace_dir / f"{kind}s/netlens"
    file = next(directory.glob("0042-*.md" if kind == "task" else "0031-*.md"))
    original = file.read_text()
    rev = _task_rev(workspace_dir) if kind == "task" else _feature_rev(workspace_dir)
    real = taskfile.read_text
    reads = []

    def reader(path, *args, **kwargs):
        text = real(path, *args, **kwargs)
        if Path(path).name == file.name:
            reads.append(1)
            file.write_text(text.replace("acceptance:", "acceptance:\n  - Intruder", 1))
        return text

    monkeypatch.setattr(record_proposal, "read_text", reader)
    monkeypatch.setattr(taskfile, "read_text", reader)
    changes = (
        {"acceptance": ["New one"]}
        if kind == "task"
        else {"acceptance": [{"id": "a1", "text": "New one."}]}
    )
    assert (
        _run(workspace_dir, tmp_path, kind, "0042" if kind == "task" else "0031", rev, changes) == 0
    )
    patch = capsys.readouterr().out
    assert len(reads) == 1
    assert "Intruder" not in patch
    removed = [
        ln[1:] for ln in patch.splitlines() if ln.startswith("-") and not ln.startswith("---")
    ]
    assert all(ln + "\n" in original for ln in removed)


def test_accented_text_stays_readable_in_the_patch(workspace_dir, tmp_path, capsys):
    from etat_major.taskfile import split_frontmatter

    text = "Latence visible à l'état — prêt"
    assert (
        _run(
            workspace_dir,
            tmp_path,
            "task",
            "0042",
            _task_rev(workspace_dir),
            {"acceptance": [text]},
        )
        == 0
    )
    patch = capsys.readouterr().out
    assert text in patch and "\\x" not in patch and "\\u" not in patch
    file = next((workspace_dir / "tasks/netlens").glob("0042-*.md"))
    added = "\n".join(ln[1:] for ln in patch.splitlines() if ln[:1] in " +" and ln[:3] != "+++")
    assert text in added
    block = "---\n" + "id: 0042\n" + "acceptance:\n  - " + text + "\n---\n"
    assert split_frontmatter(block, file)[0]["acceptance"] == [text]


def test_bidi_controls_are_still_refused(workspace_dir, tmp_path, capsys):
    rev = _task_rev(workspace_dir)
    assert _run(workspace_dir, tmp_path, "task", "0042", rev, {"acceptance": ["a‮b"]}) == 2
    assert not capsys.readouterr().out


@pytest.mark.parametrize(
    "char",
    ["͏", "ᅟ", "ᅠ", "ㅤ", "ﾠ", "⠀", "︀", "\U000e0100", "឴"],
)
def test_invisible_lookalike_characters_are_refused(workspace_dir, tmp_path, capsys, char):
    rev = _task_rev(workspace_dir)
    changes = {"acceptance": ["Same", f"Sa{char}me"]}
    assert _run(workspace_dir, tmp_path, "task", "0042", rev, changes) == 2
    captured = capsys.readouterr()
    assert not captured.out
    assert "invisible character" in captured.err


@pytest.mark.parametrize("char", ["\u00a0", "\u202f", "\u2003", "\u3000"])
def test_non_plain_spaces_are_written_as_plain_spaces(workspace_dir, tmp_path, capsys, char):
    rev = _task_rev(workspace_dir)
    changes = {"acceptance": [f"Latence visible{char}: pr\u00eate{char}?"]}
    assert _run(workspace_dir, tmp_path, "task", "0042", rev, changes) == 0
    patch = capsys.readouterr().out
    assert "Latence visible : pr\u00eate ?" in patch
    assert char not in patch


def test_decomposed_text_that_looks_like_precomposed_text_is_refused(
    workspace_dir, tmp_path, capsys
):
    rev = _task_rev(workspace_dir)
    changes = {"acceptance": ["\u00e9t\u00e9", "e\u0301te\u0301"]}
    assert _run(workspace_dir, tmp_path, "task", "0042", rev, changes) == 2
    captured = capsys.readouterr()
    assert not captured.out
    assert "NFC" in captured.err
