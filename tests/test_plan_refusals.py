"""Hostile, oversized, linked and malformed plans are refused without a traceback."""

import os
import shutil
import time

import pytest

from etat_major.cli import main
from etat_major.plan_source import refusal
from plan_support import PEOPLE, SPEC, applied, fields


def test_owner_and_initiative_come_together(plan_run, spec_kit):
    assert "together" in plan_run(spec_kit, "--owner", "maintainer", status=2)[1]
    plan_run(spec_kit, "--owner", "a@example.org", "--initiative", "x", status=2)


# Every case starts with an importable requirement, so only the named guard can refuse it.
GOOD = b"# T\n\n## Requirements\n\n- **FR-001**: a\n\n"
NO_READ = "cannot read a regular UTF-8 file up to 256 KiB"
HOSTILE = {
    "not UTF-8": (GOOD + b"\xff\n", NO_READ),
    "oversized": (GOOD + b"a" * (256 * 1024 + 1 - len(GOOD)), NO_READ),
    "control character": (GOOD + b"a\x1b[31m\n", "the file has control characters"),
    "NUL": (GOOD + b"a\x00\n", "the file has control characters"),
    "open fence": (GOOD + b"```text\n- **FR-002**: b\n", "code fence on line 7 is not closed"),
    "deep quotes": (GOOD + b"> " * 40 + b"x\n", "nested too deeply"),
    "deep lists": (GOOD + b"- " * 20 + b"x\n", "nested too deeply"),
    "no requirements": (b"just text\n", "no requirement, success criterion"),
    "empty": (b"", "no requirement, success criterion"),
}


@pytest.mark.parametrize("target", ["spec.md", "tasks.md"])
@pytest.mark.parametrize("name", HOSTILE)
def test_malformed_files_are_refused(plan_run, spec_kit, name, target):
    data, reason = HOSTILE[name]
    if target == "tasks.md" and not data.startswith(GOOD):
        pytest.skip("a task file without tasks is not malformed")
    (spec_kit / SPEC / target).write_bytes(data)
    _, err = plan_run(spec_kit, status=2)
    assert f"{SPEC}/{target}: " in err and reason in err and str(spec_kit) not in err


@pytest.mark.parametrize(
    "tail", [b"a" * (256 * 1024 - len(GOOD)), b"> " * 37 + b"x\n", b"- " * 18 + b"x\n"]
)
def test_files_at_a_limit_are_read(plan_run, spec_kit, tail):
    (spec_kit / SPEC / "spec.md").write_bytes(GOOD + tail)
    patch, err = plan_run(spec_kit)
    assert "FR-001" in patch and "with no matching field" in err


@pytest.mark.parametrize("target", ["file", "folder", "root", "specs", "nested"])
def test_symlinks_are_refused(plan_run, spec_kit, tmp_path, target):
    path = {
        "file": spec_kit / SPEC / "spec.md",
        "folder": spec_kit / SPEC,
        "root": spec_kit,
        "specs": spec_kit / "specs",
        "nested": spec_kit / SPEC / "contracts" / "extra.yaml",
    }[target]
    (spec_kit / SPEC / "contracts" / "extra.yaml").write_text("x\n")
    outside = tmp_path / "outside"
    shutil.copytree(spec_kit, outside)
    if path.is_dir():
        shutil.rmtree(path)
    path.unlink(missing_ok=True)
    path.symlink_to(outside / path.relative_to(spec_kit))
    plan_run(outside)  # what the link points to is importable, so only the link is refused
    err = plan_run(spec_kit, status=2)[1]
    assert ("it is a symlink" if target in ("root", "specs") else "not a link") in err


def test_special_files_and_missing_folders_are_refused(plan_run, spec_kit, tmp_path):
    os.mkfifo(spec_kit / SPEC / "pipe")
    assert "pipe: expected a regular file or folder" in plan_run(spec_kit, status=2)[1]
    assert "cannot read the folder" in plan_run(tmp_path / "missing", status=2)[1]


def test_too_many_entries_and_depth_are_refused(plan_run, spec_kit):
    deep = spec_kit / SPEC / "/".join("d" * 12)
    deep.mkdir(parents=True)
    assert "deep" in plan_run(spec_kit, status=2)[1]
    shutil.rmtree(spec_kit / SPEC / "d")
    for n in range(2001):
        (spec_kit / SPEC / f"n{n}").touch()
    assert "2000 entries" in plan_run(spec_kit, status=2)[1]


def test_too_many_features_ask_for_a_selection(plan_run, spec_kit):
    for n in range(2, 23):
        shutil.copytree(spec_kit / SPEC, spec_kit / "specs" / f"{n:03}-copy")
    assert "--only" in plan_run(spec_kit, status=2)[1]


@pytest.mark.parametrize("project", ["../x", "drafts", "Bad", "a/b"])
def test_unsafe_projects_are_refused(plan_run, spec_kit, project):
    assert "safe project identifier" in plan_run(spec_kit, project=project, status=2)[1]


def test_unreadable_workspaces_are_refused(plan_run, workspace_dir, spec_kit, tmp_path):
    shutil.rmtree(workspace_dir / "features" / "netlens")
    (workspace_dir / "features" / "netlens").symlink_to(tmp_path)
    plan_run(spec_kit, status=2)
    shutil.rmtree(workspace_dir)
    plan_run(spec_kit, status=2)


def test_hostile_text_cannot_add_fields_or_files(plan_run, workspace_dir, spec_kit):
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
    new, err = applied(plan_run, workspace_dir, spec_kit)
    (text,) = new.values()
    meta = fields(text)
    assert [item["id"] for item in meta["acceptance"]] == ["FR-001", "FR-002", "FR-007"]
    assert "accepted_by" not in meta and meta["status"] == "proposed"
    assert "hunter2" not in text + err and "example.org" not in text + err


@pytest.mark.parametrize(
    "text",
    [
        "- " * 60_000,
        "[" * 200_000,
        "- **FR-001**: a\n" * 14_000,
        "a/" * 100_000,
        "```\n" + "`" * 250_000 + "a",
        "~~~\n" + "~ " * 120_000 + "a",
        "- [" + " " * 250_000 + "a b",
        "- [a" + " " * 250_000 + "b",
        "## " + "a/" * 100_000,
        "# a\n" * 60_000,
        "**a**: b\n" * 25_000,
        "**a** " * 40_000,
        "- **FR-001**: " + "\u00a0" * 120_000,
    ],
    ids=range(13),
)
@pytest.mark.parametrize("name", ["spec.md", "tasks.md"])
def test_hostile_markdown_is_parsed_quickly(plan_run, spec_kit, workspace_dir, name, text):
    head = "# T\n\n" if text.startswith("**") else "# T\n\n## Requirements\n\n- **FR-000**: ok\n\n"
    (spec_kit / SPEC / name).write_text(f"{head}{text}\n")
    start = time.monotonic()
    argv = ["plan", "propose", str(spec_kit), "--project", "netlens", *PEOPLE]
    assert main([*argv, "--workspace", str(workspace_dir)]) in (0, 2)
    assert time.monotonic() - start < 30


@pytest.mark.parametrize("end", ["text ```", "``", "~~~", "``` text"])
def test_a_fence_needs_a_real_closing_line(plan_run, spec_kit, end):
    (spec_kit / SPEC / "spec.md").write_text(
        f"# T\n\n## Requirements\n\n- **FR-001**: a\n\n```text\n- **FR-002**: b\n{end}\n"
    )
    assert "code fence on line 7 is not closed" in plan_run(spec_kit, status=2)[1]


def test_closed_fences_are_accepted(plan_run, spec_kit):
    (spec_kit / SPEC / "spec.md").write_text(
        "# T\n\n## Requirements\n\n- **FR-001**: a\n\n"
        "  ```text\n  b\n  ````  \n\n> ~~~\n> c\n> ~~~\n"
    )
    assert "FR-001" in plan_run(spec_kit)[0]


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


def test_total_size_and_task_count_are_bounded(plan_run, spec_kit, monkeypatch):
    monkeypatch.setattr("etat_major.plan_import.MAX_TASKS", 1)
    assert "more than 1 tasks" in plan_run(spec_kit, *PEOPLE, status=2)[1]
    monkeypatch.setattr("etat_major.plan_source.MAX_TOTAL_KIB", 1)
    assert "KiB of text" in plan_run(spec_kit, status=2)[1]
