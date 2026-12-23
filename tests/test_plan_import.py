"""Importing a Spec Kit or OpenSpec folder prints a patch of proposed records."""

import os
import re
import shutil
import time
from pathlib import Path

import pytest

from etat_major.cli import main
from etat_major.plan_source import refusal
from etat_major.taskfile import split_frontmatter
from etat_major.workspace import load_workspace
from patch_support import apply_patch

PLANS = Path(__file__).parent / "fixtures" / "plans"
SPEC = "specs/001-scan-history"
CHANGE = "openspec/changes/add-scan-export"
PEOPLE = ("--owner", "maintainer", "--initiative", "networking")


@pytest.fixture
def spec_kit(tmp_path):
    return Path(shutil.copytree(PLANS / "spec-kit", tmp_path / "spec-kit"))


@pytest.fixture
def openspec(tmp_path):
    return Path(shutil.copytree(PLANS / "openspec", tmp_path / "openspec-project"))


@pytest.fixture
def run(workspace_dir, capsys):
    def call(folder, *extra, status=0, project="netlens"):
        argv = ["plan", "propose", str(folder), "--project", project]
        code = main([*argv, "--workspace", str(workspace_dir), *extra])
        out, err = capsys.readouterr()
        assert code == status, err
        assert "Traceback" not in err
        if status:
            assert out == "" and err.startswith("error: ")
        return out, err

    return call


def tree(root):
    return {p: p.read_bytes() for p in Path(root).rglob("*") if p.is_file()}


def applied(run, workspace, folder, *extra):
    """Apply the printed patch, check the workspace, and return the new records."""
    before, source = tree(workspace), tree(folder)
    patch, err = run(folder, *extra)
    assert tree(workspace) == before and tree(folder) == source
    apply_patch(workspace, patch)
    loaded = load_workspace(workspace, validate_all=True)
    assert loaded.issues == ()
    old = {p.relative_to(workspace).as_posix() for p in before}
    new = {p.relative_to(workspace).as_posix(): p.read_text() for p in workspace.rglob("*.md")}
    return {name: text for name, text in new.items() if name not in old}, err


def fields(text):
    return split_frontmatter(text, Path("record.md"))[0]


def test_spec_kit_feature_becomes_a_proposed_feature(run, workspace_dir, spec_kit):
    new, _ = applied(run, workspace_dir, spec_kit)
    assert list(new) == ["features/netlens/0032-001-scan-history.md"]
    text = new["features/netlens/0032-001-scan-history.md"]
    meta = fields(text)
    assert meta["status"] == "proposed" and meta["title"] == "Scan History"
    assert meta["problem"].startswith("Keep past scans") and "last week's." in meta["problem"]
    accepted = {item["id"]: item["text"] for item in meta["acceptance"]}
    assert list(accepted) == ["FR-001", "FR-002", "FR-004", "SC-001", "US1-1", "US1-2"]
    assert accepted["FR-002"].endswith("asks: - one scan - all scans")
    assert "[NEEDS CLARIFICATION: how many scans?]" in accepted["FR-004"]
    assert accepted["US1-1"].endswith("**Then** new hosts are listed first.")
    assert f"`{SPEC}/spec.md`" in text


def test_spec_kit_tasks_are_drafts_even_when_ticked(run, workspace_dir, spec_kit):
    new, _ = applied(run, workspace_dir, spec_kit, *PEOPLE)
    first, second = (new[name] for name in sorted(new) if name.startswith("tasks/"))
    meta = fields(first)
    assert meta["status"] == "draft" and meta["id"] == "0043"
    assert meta["title"] == "001-scan-history: Phase 1: Setup (Shared Infrastructure)"
    assert meta["owner"] == "maintainer" and meta["initiative"] == "networking"
    assert meta["acceptance"][1] == ("T002 Add a migration test in tests/history/MigrationTest.kt")
    assert f"`{SPEC}/tasks.md`" in first and "ticks 2 of 2 items" in first
    assert [item[:4] for item in fields(second)["acceptance"]] == ["T003", "T004"]
    feature = next(text for name, text in new.items() if name.startswith("features/"))
    assert fields(feature)["tasks"] == ["task:netlens/0043", "task:netlens/0044"]


@pytest.mark.parametrize("kind", ["spec-kit", "openspec"])
def test_nothing_is_reviewed_accepted_or_decided(run, workspace_dir, kind):
    new, _ = applied(run, workspace_dir, PLANS / kind, *PEOPLE)
    assert {name.split("/")[0] for name in new} == {"features", "tasks"}
    for name, text in new.items():
        meta = fields(text)
        assert meta["status"] == ("proposed" if name.startswith("features") else "draft")
        for key in ("accepted_by", "accepted_on", "evidence", "decisions", "reviewed_by"):
            assert key not in meta
        assert re.search(r"Source: `(specs|openspec)/", text)


def test_openspec_change_becomes_a_proposed_feature(run, workspace_dir, openspec):
    new, _ = applied(run, workspace_dir, openspec, *PEOPLE)
    text = new["features/netlens/0032-add-scan-export.md"]
    meta = fields(text)
    assert meta["title"] == "add-scan-export"
    assert meta["problem"] == (
        "People copy scan results by hand into a report. They make mistakes when they do."
    )
    assert meta["outcome"] == (
        "Add an export button to a saved scan; **BREAKING**: remove the copy button"
    )
    assert [item["text"] for item in meta["acceptance"]] == [
        "Export a scan: The app SHALL write a saved scan to a CSV file.",
        "MODIFIED: List scans: The app SHALL list saved scans with an export action.",
        "REMOVED: Copy a scan: **Reason**: The export replaces it.",
    ]
    for path in ("proposal.md", "specs/scan-export/spec.md", "specs/scan-list/spec.md"):
        assert f"`{CHANGE}/{path}`" in text
    tasks = [fields(new[name]) for name in sorted(new) if name.startswith("tasks/")]
    assert [task["title"] for task in tasks] == [
        "add-scan-export: 1. Export",
        "add-scan-export: 2. Release",
    ]
    assert tasks[0]["acceptance"][1:] == [
        "1.2 Test names with commas - Include quotes",
        "1.2.1 Test an empty scan",
    ]


def test_unmapped_spec_kit_content_is_listed(run, spec_kit):
    _, err = run(spec_kit)
    for expected in (
        ".specify: ",
        f"{SPEC}/plan.md: ",
        f"{SPEC}/contracts/history.yaml: ",
        f"{SPEC}/checklists/requirements.md: ",
        f'{SPEC}/spec.md:5: "Status"',
        f'{SPEC}/spec.md:11: "Session 2026-05-15"',
        f'{SPEC}/spec.md:17: "User Story 1 - Compare two scans (Priority: P1)"',
        "FR-003: the redaction check",
        '"Edge Cases"',
        '"Key Entities',
        "give --owner and --initiative",
    ):
        assert expected in err, expected
    assert "/system/history" not in err


def test_unmapped_task_content_is_listed(run, spec_kit):
    _, err = run(spec_kit, *PEOPLE)
    path = f"{SPEC}/tasks.md"
    assert re.search(rf"{path}:\d+: task item: the redaction check", err)
    assert '"Dependencies & Execution Order"' in err
    assert '"Phase 1: Setup (Shared Infrastructure)": 2 blocks' in err
    assert '"Tests for User Story 1"' in err


def test_unmapped_openspec_content_is_listed(run, openspec):
    _, err = run(openspec, *PEOPLE)
    for expected in (
        "openspec/config.yaml: ",
        "openspec/specs: ",
        "openspec/changes/archive: ",
        f"{CHANGE}/.openspec.yaml: ",
        f"{CHANGE}/design.md: ",
        '"File formats": 2 blocks',
        '"Impact"',
        '"Purpose"',
        '"Scenario: One scan"',
        '"RENAMED Requirements"',
    ):
        assert expected in err, expected


def test_every_source_line_is_kept_or_listed(run, spec_kit):
    """Each block of the source is in the patch, or its section is on the list."""
    spec = spec_kit / SPEC / "spec.md"
    spec.write_text(
        "# Feature Specification: T\n\n[ref]: https://example.org\n\nUnderlined\n===\n\n"
        "## Requirements\n\n- **FR-001**: One.\n\n  Second paragraph.\n\n  ~~~text\n  x\n  ~~~\n"
        "- A loose bullet\n\n> quoted\n\n## Empty\n"
    )
    patch, err = run(spec_kit)
    assert "One. - Second paragraph." in patch
    assert '"Requirements": 3 blocks' in err
    assert '"Feature Specification: T": 2 blocks' in err
    assert '"Empty"' in err


def test_ids_follow_existing_records(run, workspace_dir, spec_kit):
    folder = workspace_dir / "features" / "netlens"
    text = (folder / "0031-latency-graph.md").read_text()
    (folder / "0032-other.md").write_text(re.sub(r"id: .*0031.*", "id: 0032", text, count=1))
    patch, _ = run(spec_kit, *PEOPLE)
    assert "b/features/netlens/0033-001-scan-history.md" in patch
    apply_patch(workspace_dir, patch)
    again, _ = run(spec_kit, *PEOPLE)
    assert "b/features/netlens/0034-" in again and "b/tasks/netlens/0045-" in again


def test_a_project_without_records_starts_at_one(run, spec_kit):
    patch, _ = run(spec_kit, project="fresh")
    assert "b/features/fresh/0001-001-scan-history.md" in patch


def test_long_lists_are_cut_out_loud_and_long_groups_are_split(run, workspace_dir, spec_kit):
    rows = "\n".join(f"- **FR-{n:03}**: Rule {n}." for n in range(1, 26))
    (spec_kit / SPEC / "spec.md").write_text(
        f"# Feature Specification: Many\n\n## Requirements\n\n{rows}\n- **FR-001**: Again.\n"
    )
    boxes = "\n".join(f"- [x] T{n:03} Do step {n}" for n in range(1, 46))
    (spec_kit / SPEC / "tasks.md").write_text(
        f"# Tasks\n\n## Build\n\n{boxes}\n- [ ] T001 Do step 1"
    )
    new, err = applied(run, workspace_dir, spec_kit, *PEOPLE)
    tasks = [fields(new[name]) for name in sorted(new) if name.startswith("tasks/")]
    assert [len(task["acceptance"]) for task in tasks] == [20, 20, 5]
    assert tasks[2]["title"] == "001-scan-history: Build (3 of 3)"
    assert "FR-021: over the 20-item limit" in err and "FR-025: " in err
    assert "FR-001: the id is repeated" in err
    assert "task item: the group repeats it" in err


def test_only_selects_and_lists_the_rest(run, spec_kit):
    shutil.copytree(spec_kit / SPEC, spec_kit / "specs" / "002-other")
    patch, err = run(spec_kit, "--only", "002-other")
    assert "0032-002-other.md" in patch and "001-scan-history" not in patch
    assert f"{SPEC}: not selected by --only" in err
    assert "no-such" in run(spec_kit, "--only", "no-such", status=2)[1]


def test_a_folder_without_a_plan_file_is_listed(run, spec_kit):
    (spec_kit / "specs" / "003-notes").mkdir()
    (spec_kit / "specs" / "003-notes" / "notes.md").write_text("x")
    (spec_kit / "specs" / "bad name").mkdir()
    (spec_kit / "specs" / "README.md").write_text("x")
    _, err = run(spec_kit)
    assert "specs/003-notes: no spec.md" in err
    assert "specs/bad name: " in err and "specs/README.md: " in err


def test_format_is_detected_or_named(run, spec_kit, openspec, tmp_path):
    shutil.copytree(openspec / "openspec", spec_kit / "openspec")
    assert "--from" in run(spec_kit, status=2)[1]
    assert "add-scan-export" in run(spec_kit, "--from", "openspec")[0]
    assert "001-scan-history" in run(spec_kit, "--from", "spec-kit")[0]
    (tmp_path / "empty").mkdir()
    assert "specs or openspec" in run(tmp_path / "empty", status=2)[1]


def test_owner_and_initiative_come_together(run, spec_kit):
    assert "together" in run(spec_kit, "--owner", "maintainer", status=2)[1]
    run(spec_kit, "--owner", "a@example.org", "--initiative", "x", status=2)


HOSTILE = {
    "not UTF-8": b"# Feature Specification: \xff\n",
    "control character": b"# Feature Specification: a\x1b[31m\n",
    "NUL": b"# Feature Specification: a\x00\n",
    "open fence": b"# T\n\n## Requirements\n\n- **FR-001**: a\n\n```text\n- **FR-002**: b\n",
    "deep nesting": b"# T\n\n" + b"> " * 200 + b"x\n",
    "oversized": b"# T\n" + b"a" * (256 * 1024),
    "no requirements": b"just text\n",
    "empty": b"",
}


@pytest.mark.parametrize("name", HOSTILE)
def test_malformed_files_are_refused(run, spec_kit, name):
    (spec_kit / SPEC / "spec.md").write_bytes(HOSTILE[name])
    _, err = run(spec_kit, status=2)
    assert "001-scan-history" in err and str(spec_kit) not in err


@pytest.mark.parametrize("target", ["file", "folder", "root", "specs", "nested"])
def test_symlinks_are_refused(run, spec_kit, tmp_path, target):
    outside = tmp_path / "outside"
    shutil.copytree(spec_kit, outside)
    path = {
        "file": spec_kit / SPEC / "spec.md",
        "folder": spec_kit / SPEC,
        "root": spec_kit,
        "specs": spec_kit / "specs",
        "nested": spec_kit / SPEC / "contracts" / "extra.yaml",
    }[target]
    if path.is_dir():
        shutil.rmtree(path)
    path.unlink(missing_ok=True)
    path.symlink_to(outside / path.relative_to(spec_kit) if target != "root" else outside)
    run(spec_kit, status=2)


def test_special_files_and_missing_folders_are_refused(run, spec_kit, tmp_path):
    os.mkfifo(spec_kit / SPEC / "pipe")
    run(spec_kit, status=2)
    run(tmp_path / "missing", status=2)


def test_too_many_entries_and_depth_are_refused(run, spec_kit):
    deep = spec_kit / SPEC / "/".join("d" * 12)
    deep.mkdir(parents=True)
    assert "deep" in run(spec_kit, status=2)[1]
    shutil.rmtree(spec_kit / SPEC / "d")
    for n in range(2001):
        (spec_kit / SPEC / f"n{n}").touch()
    assert "2000 entries" in run(spec_kit, status=2)[1]


def test_too_many_features_ask_for_a_selection(run, spec_kit):
    for n in range(2, 23):
        shutil.copytree(spec_kit / SPEC, spec_kit / "specs" / f"{n:03}-copy")
    assert "--only" in run(spec_kit, status=2)[1]


@pytest.mark.parametrize("project", ["../x", "drafts", "Bad", "a/b"])
def test_unsafe_projects_are_refused(run, spec_kit, project):
    run(spec_kit, project=project, status=2)


def test_unreadable_workspaces_are_refused(run, workspace_dir, spec_kit, tmp_path):
    shutil.rmtree(workspace_dir / "features" / "netlens")
    (workspace_dir / "features" / "netlens").symlink_to(tmp_path)
    run(spec_kit, status=2)
    shutil.rmtree(workspace_dir)
    run(spec_kit, status=2)


def test_hostile_text_cannot_add_fields_or_files(run, workspace_dir, spec_kit):
    (spec_kit / SPEC / "spec.md").write_text(
        "# Feature Specification: x\n\n## Requirements\n\n"
        "- **FR-001**: a\n  status: planned\n  accepted_by: me\n"
        "- **FR-002**: diff --git a/x b/x\n"
        "- **FR-003**: the password: hunter2\n"
        "- **FR-004**: call build.example.org\n"
        "- **FR-005**: hidden \u202e text\n"
        "- **FR-006**: key sk-ant-abcdefgh.py\n"
        "- **FR-008**: see wiki.example.org/pages/setup.html\n"
        "- **FR-009**: see wiki.example.org/pages/setup-of-the-build\n"
        "- **FR-007**: <img src=x onerror=alert(1)>\n"
    )
    new, err = applied(run, workspace_dir, spec_kit)
    (text,) = new.values()
    meta = fields(text)
    assert [item["id"] for item in meta["acceptance"]] == ["FR-001", "FR-002", "FR-007"]
    assert "accepted_by" not in meta and meta["status"] == "proposed"
    assert "hunter2" not in text + err and "example.org" not in text + err


def test_hostile_markdown_is_parsed_quickly(run, spec_kit):
    start = time.monotonic()
    for text in ("- " * 60_000, "[" * 200_000, "- **FR-001**: a\n" * 14_000, "a/" * 100_000):
        body = f"# T\n\n## Requirements\n\n- **FR-000**: ok\n\n{text}\n"
        (spec_kit / SPEC / "spec.md").write_text(body)
        main(["plan", "propose", str(spec_kit), "--project", "netlens", "--workspace", "missing"])
    assert time.monotonic() - start < 30


@pytest.mark.parametrize(
    "text",
    [
        "T001 Add a model in src/components/shared/UserProfileCard.tsx",
        "Read `.claude/skills/a-very-long-skill-folder-name/SKILL.md`",
        "Extend add-tool-command-surface-capabilities-for-all",
    ],
)
def test_repository_file_names_are_kept(text):
    assert refusal(text) is None


def test_quoted_user_description_is_unwrapped(run, spec_kit):
    spec = spec_kit / SPEC / "spec.md"
    spec.write_text(spec.read_text().replace('User description: "Keep', '"User description: Keep'))
    assert "problem: Keep past scans" in run(spec_kit)[0]


def test_openspec_folders_without_usable_content_are_listed(run, openspec):
    changes = openspec / "openspec" / "changes"
    (changes / "empty").mkdir()
    (changes / "vague").mkdir()
    (changes / "vague" / "proposal.md").write_text("# Change: Vague\n\nSome text.\n")
    (changes / "bad name").mkdir()
    (changes / "note.md").write_text("x")
    (changes / "add-scan-export" / "specs" / "bad name").mkdir()
    (changes / "add-scan-export" / "specs" / "bad name" / "spec.md").write_text("x")
    _, err = run(openspec)
    for expected in (
        "changes/empty: no proposal.md",
        "vague/proposal.md: no Why",
        "changes/bad name: ",
        "changes/note.md: ",
        "specs/bad name/spec.md: ",
    ):
        assert expected in err, expected


def test_change_title_and_long_why(run, openspec):
    proposal = openspec / CHANGE / "proposal.md"
    long = "word " * 150
    proposal.write_text(f"# Change: Export scans\n\n## Why\n\n{long}\n\n{long}\n\nShort end.\n")
    patch, err = run(openspec)
    assert "title: Export scans" in patch and "Short end" not in patch
    assert err.count('"Why": text: it does not fit') == 2


def test_long_or_unsafe_titles_fall_back_to_the_folder(run, spec_kit):
    path = spec_kit / SPEC
    spec, tasks = path / "spec.md", path / "tasks.md"
    spec.write_text(spec.read_text().replace("Scan History", "at build.example.org", 1))
    tasks.write_text(f"## {'x ' * 600}\n\n- [ ] T1 One\n")
    patch, err = run(spec_kit, *PEOPLE)
    assert "title: 001-scan-history\n" in patch and "title: '001-scan-history: Tasks'" in patch
    assert "title: the redaction check" in err and "group title: " in err


def test_total_size_and_task_count_are_bounded(run, spec_kit, monkeypatch):
    monkeypatch.setattr("etat_major.plan_import.MAX_TASKS", 1)
    assert "more than 1 tasks" in run(spec_kit, *PEOPLE, status=2)[1]
    monkeypatch.setattr("etat_major.plan_source.MAX_TOTAL_KIB", 1)
    assert "KiB of text" in run(spec_kit, status=2)[1]
