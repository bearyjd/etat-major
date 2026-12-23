"""What a plan import does not carry over is listed on stderr, never dropped."""

import re
import shutil

from plan_support import CHANGE, PEOPLE, SPEC


def test_unmapped_spec_kit_content_is_listed(plan_run, spec_kit):
    _, err = plan_run(spec_kit)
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


def test_unmapped_task_content_is_listed(plan_run, spec_kit):
    _, err = plan_run(spec_kit, *PEOPLE)
    path = f"{SPEC}/tasks.md"
    assert re.search(rf"{path}:\d+: task item: the redaction check", err)
    assert '"Dependencies & Execution Order"' in err
    assert '"Phase 1: Setup (Shared Infrastructure)": 2 blocks' in err
    assert '"Tests for User Story 1"' in err


def test_unmapped_openspec_content_is_listed(plan_run, openspec):
    _, err = plan_run(openspec, *PEOPLE)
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


def test_every_source_line_is_kept_or_listed(plan_run, spec_kit):
    """Each block of the source is in the patch, or its section is on the list."""
    spec = spec_kit / SPEC / "spec.md"
    spec.write_text(
        "# Feature Specification: T\n\n[ref]: https://example.org\n\nUnderlined\n===\n\n"
        "## Requirements\n\n- **FR-001**: One.\n\n  Second paragraph.\n\n  ~~~text\n  x\n  ~~~\n"
        "- A loose bullet\n\n> quoted\n\n## Empty\n"
    )
    patch, err = plan_run(spec_kit)
    assert "One. - Second paragraph." in patch
    assert '"Requirements": 3 blocks' in err
    assert '"Feature Specification: T": 2 blocks' in err
    assert '"Empty"' in err


def test_only_selects_and_lists_the_rest(plan_run, spec_kit):
    shutil.copytree(spec_kit / SPEC, spec_kit / "specs" / "002-other")
    patch, err = plan_run(spec_kit, "--only", "002-other")
    assert "0032-002-other.md" in patch and "001-scan-history" not in patch
    assert f"{SPEC}: not selected by --only" in err
    assert "no-such" in plan_run(spec_kit, "--only", "no-such", status=2)[1]


def test_a_folder_without_a_plan_file_is_listed(plan_run, spec_kit):
    (spec_kit / "specs" / "003-notes").mkdir()
    (spec_kit / "specs" / "003-notes" / "notes.md").write_text("x")
    (spec_kit / "specs" / "bad name").mkdir()
    (spec_kit / "specs" / "README.md").write_text("x")
    _, err = plan_run(spec_kit)
    assert "specs/003-notes: no spec.md" in err
    assert "specs/bad name: " in err and "specs/README.md: " in err


def test_openspec_folders_without_usable_content_are_listed(plan_run, openspec):
    changes = openspec / "openspec" / "changes"
    (changes / "empty").mkdir()
    (changes / "vague").mkdir()
    (changes / "vague" / "proposal.md").write_text("# Change: Vague\n\nSome text.\n")
    (changes / "bad name").mkdir()
    (changes / "note.md").write_text("x")
    (changes / "add-scan-export" / "specs" / "bad name").mkdir()
    (changes / "add-scan-export" / "specs" / "bad name" / "spec.md").write_text("x")
    _, err = plan_run(openspec)
    for expected in (
        "changes/empty: no proposal.md",
        "vague/proposal.md: no Why",
        "changes/bad name: ",
        "changes/note.md: ",
        "specs/bad name/spec.md: ",
    ):
        assert expected in err, expected


def test_headings_over_imported_items_are_listed(plan_run, spec_kit):
    """A heading can change what an item means, so it is listed when no record holds it."""
    (spec_kit / SPEC / "spec.md").write_text(
        "# Feature Specification: Export\n\n## User Scenarios & Testing\n\n"
        "### User Story 1 - Export scan history as CSV (Priority: P1)\n\n"
        "#### Acceptance Scenarios\n\n1. **Given** a scan, **When** x, **Then** y\n\n"
        "## Requirements\n\n### Deferred to version 2, not in this release\n\n"
        "- **FR-001**: Export to PDF\n"
    )
    (spec_kit / SPEC / "tasks.md").write_text(
        "# Tasks: Export\n\n## Phase 1\n\n### Deferred: do not build\n\n#### Models\n\n- [ ] T1 a\n"
        "\n## Phase 2\n\n- [ ] T2 use `/system/history`\n"
    )
    patch, err = plan_run(spec_kit, *PEOPLE)
    assert "FR-001" in patch and "Phase 1" in patch and "Phase 2" not in patch
    for line, title in (
        ("spec.md:3", "User Scenarios & Testing"),
        ("spec.md:5", "User Story 1 - Export scan history as CSV (Priority: P1)"),
        ("spec.md:7", "Acceptance Scenarios"),
        ("spec.md:11", "Requirements"),
        ("spec.md:13", "Deferred to version 2, not in this release"),
        ("tasks.md:1", "Tasks: Export"),
        ("tasks.md:5", "Deferred: do not build"),
        ("tasks.md:7", "Models"),
        ("tasks.md:11", "Phase 2"),
    ):
        assert f'{SPEC}/{line}: "{title}": heading not kept' in err, title
    assert '"Phase 1"' not in err and '"Feature Specification: Export"' not in err


def test_openspec_headings_no_record_holds_are_listed(plan_run, openspec):
    (openspec / CHANGE / "proposal.md").write_text(
        "# Change: Export\n\n## Why\n\n## What Changes\n\nAdd a button.\n"
    )
    (openspec / CHANGE / "specs" / "scan-export" / "spec.md").write_text(
        "# Later release\n\n## ADDED Requirements\n\n### Requirement: A\n\nOne.\n\n"
        "## MODIFIED Requirements (deferred)\n\n### Requirement: B\n\nTwo.\n"
    )
    patch, err = plan_run(openspec)
    assert "A: One." in patch and "MODIFIED: B: Two." in patch
    for title in ("Why", "Later release", "MODIFIED Requirements (deferred)"):
        assert f'"{title}": heading not kept' in err, title
    for title in ("What Changes", "ADDED Requirements", "Requirement: A"):
        assert f'"{title}"' not in err, title


def test_marks_other_than_a_tick_are_listed(plan_run, spec_kit):
    (spec_kit / SPEC / "tasks.md").write_text(
        "# Tasks\n\n## Build\n\n- [ ] T1 a\n- [x] T2 b\n- [X] T3 c\n- [-] T4 d\n"
    )
    patch, err = plan_run(spec_kit, *PEOPLE)
    assert "ticks 2 of 4 items" in patch
    assert f'{SPEC}/tasks.md:8: "-": checkbox mark not kept' in err
    assert err.count("checkbox mark") == 1


def test_files_of_a_skipped_spec_kit_folder_are_listed(plan_run, spec_kit):
    folder = spec_kit / "specs" / "002-b"
    folder.mkdir()
    (folder / "spec.md").write_text("# T\n\n## Requirements\n\n- System MUST keep scans.\n")
    (folder / "tasks.md").write_text("- [ ] One\n- [ ] Two\n")
    (folder / "plan.md").write_text("x\n")
    _, err = plan_run(spec_kit, *PEOPLE)
    assert "specs/002-b/spec.md: no requirement" in err
    for name in ("tasks.md", "plan.md"):
        assert f"specs/002-b/{name}: not read, because its folder was skipped" in err


def test_files_of_a_skipped_openspec_change_are_listed(plan_run, openspec):
    folder = openspec / "openspec" / "changes" / "zz"
    (folder / "specs" / "a").mkdir(parents=True)
    (folder / "proposal.md").write_text("## Motivation\n\nText.\n")
    (folder / "specs" / "a" / "spec.md").write_text("")
    for name in ("tasks.md", "design.md"):
        (folder / name).write_text("- [ ] One\n")
    _, err = plan_run(openspec, *PEOPLE)
    assert "changes/zz/proposal.md: no Why" in err
    assert "changes/zz/specs/a/spec.md: the file is empty" in err
    for name in ("tasks.md", "design.md"):
        assert f"changes/zz/{name}: not read, because its folder was skipped" in err


def test_scenarios_under_a_bulleted_label_are_kept_or_listed(plan_run, spec_kit):
    (spec_kit / SPEC / "spec.md").write_text(
        "# Feature Specification: Export\n\n## Requirements\n\n- **FR-001**: Export CSV\n\n"
        "### User Story 1 - Export\n\n- **Acceptance Scenarios**:\n"
        "  1. **Given** a scan, **When** exported, **Then** a file is saved\n"
        "     - Dated name\n"
        "  2. **Given** no scan, **Then** nothing is saved\n"
        "- Acceptance Scenarios:\n\n  Deferred: do not build.\n\n  - Offline is out of scope\n"
        "\n### Notes\n\n- Acceptance Scenarios\n  - **Given** no story, **Then** list this\n"
    )
    patch, err = plan_run(spec_kit)
    assert "US1-1" in patch and "a file is saved - Dated" in patch
    assert "US1-2" in patch and "nothing is saved" in patch
    assert "US1-3" not in patch and "Deferred" not in patch and "no story" not in patch
    assert f'{SPEC}/spec.md:7: "User Story 1 - Export": 2 blocks with no matching field' in err
    assert f'{SPEC}/spec.md:19: "Notes": 1 block with no matching field' in err
