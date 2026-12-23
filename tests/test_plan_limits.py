"""Each limit and check of a plan import is shown to be the one that acts."""

import shutil

import pytest

from etat_major.plan_source import refusal
from plan_support import CHANGE, PEOPLE, SPEC


def _spec(folder, body, name="spec.md"):
    (folder / SPEC / name).write_text(f"# T\n\n## Requirements\n\n{body}\n")


def test_one_folder_and_the_whole_plan_have_an_entry_limit(plan_run, spec_kit):
    for n in range(2001):
        (spec_kit / "specs" / f"n{n}").touch()
    assert "specs: folder exceeds 2000 entries" in plan_run(spec_kit, status=2)[1]
    for n in range(2001):
        (spec_kit / "specs" / f"n{n}").unlink()
    for folder in ("a", "b"):
        (spec_kit / SPEC / folder).mkdir()
        for n in range(1001):
            (spec_kit / SPEC / folder / f"n{n}").touch()
    assert "the plan exceeds 2000 entries; use --only" in plan_run(spec_kit, status=2)[1]


def test_text_over_the_field_limit_is_listed(plan_run, spec_kit):
    longest = "a " * 499 + "ab"
    _spec(spec_kit, f"- **FR-001**: {longest}\n- **FR-002**: over {longest}")
    patch, err = plan_run(spec_kit)
    assert patch.count("FR-00") == 1 and "FR-001" in patch
    assert f"{SPEC}/spec.md:6: FR-002: it is over 1000 characters" in err


def test_empty_task_items_are_listed(plan_run, spec_kit):
    _spec(spec_kit, "- [ ] T1 a\n- [ ]", "tasks.md")
    patch, err = plan_run(spec_kit, *PEOPLE)
    assert "T1 a" in patch and f"{SPEC}/tasks.md:6: task item: it is empty" in err


def test_a_byte_order_mark_does_not_hide_the_title(plan_run, spec_kit):
    (spec_kit / SPEC / "spec.md").write_text(
        "\ufeff# Feature Specification: Export\n\n## Requirements\n\n- **FR-001**: a\n"
    )
    assert "title: Export\n" in plan_run(spec_kit)[0]


def test_a_fence_opened_on_the_last_line_is_refused(plan_run, spec_kit):
    (spec_kit / SPEC / "spec.md").write_text("## Requirements\n\n- **FR-001**: a\n\n```")
    assert "code fence on line 5 is not closed" in plan_run(spec_kit, status=2)[1]


def test_a_key_that_looks_like_a_file_name_is_refused():
    assert "credential" in refusal("Read keys/AKIAIOSFODNN7EXAMPLE.py")


@pytest.mark.parametrize("name", ["bad name", "AKIAIOSFODNN7EXAMPLE"])
def test_folders_whose_path_cannot_be_kept_are_listed(plan_run, spec_kit, openspec, name):
    shutil.copytree(spec_kit / SPEC, spec_kit / "specs" / name)
    shutil.copytree(openspec / CHANGE, openspec / "openspec" / "changes" / name)
    for folder in (spec_kit, openspec):
        patch, err = plan_run(folder)
        assert name not in patch and "AKIA" not in err
        assert err.count("the name has characters a source path cannot keep") == 1


@pytest.mark.parametrize(
    "project", ["ab-" * 43 + "a", "akiaiosfodnn7example", "sk-ant-abcdefghijklmnop"]
)
def test_long_or_key_like_projects_are_refused(plan_run, spec_kit, project):
    assert "safe project identifier" in plan_run(spec_kit, project=project, status=2)[1]


def test_the_initiative_is_checked(plan_run, spec_kit):
    people = ("--owner", "maintainer", "--initiative", "a@example.org")
    assert "field 'initiative'" in plan_run(spec_kit, *people, status=2)[1]


def test_a_named_format_must_be_there(plan_run, spec_kit):
    assert "no openspec folder here" in plan_run(spec_kit, "--from", "openspec", status=2)[1]


def test_a_linked_openspec_change_is_refused(plan_run, openspec, tmp_path):
    shutil.copytree(openspec / CHANGE, tmp_path / "outside")
    (openspec / "openspec" / "changes" / "linked").symlink_to(tmp_path / "outside")
    err = plan_run(openspec, status=2)[1]
    assert "openspec/changes/linked: expected a regular file or folder, not a link" in err


def test_unmapped_openspec_task_content_is_listed(plan_run, openspec):
    path = f"{CHANGE}/tasks.md"
    (openspec / path).write_text("## 1. Build\n\n- [ ] 1.1 a\n\n## Notes\n\nNot before May.\n")
    _, err = plan_run(openspec, *PEOPLE)
    assert f'{path}:5: "Notes": 1 block with no matching field' in err
