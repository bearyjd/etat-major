"""Importing a Spec Kit or OpenSpec folder prints a patch of proposed records."""

import re
import shutil

import pytest

from patch_support import apply_patch
from plan_support import CHANGE, PEOPLE, PLANS, SPEC, applied, fields


def test_spec_kit_feature_becomes_a_proposed_feature(plan_run, workspace_dir, spec_kit):
    new, _ = applied(plan_run, workspace_dir, spec_kit)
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


def test_spec_kit_tasks_are_drafts_even_when_ticked(plan_run, workspace_dir, spec_kit):
    new, _ = applied(plan_run, workspace_dir, spec_kit, *PEOPLE)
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
def test_nothing_is_reviewed_accepted_or_decided(plan_run, workspace_dir, kind):
    new, _ = applied(plan_run, workspace_dir, PLANS / kind, *PEOPLE)
    assert {name.split("/")[0] for name in new} == {"features", "tasks"}
    for name, text in new.items():
        meta = fields(text)
        assert meta["status"] == ("proposed" if name.startswith("features") else "draft")
        for key in ("accepted_by", "accepted_on", "evidence", "decisions", "reviewed_by"):
            assert key not in meta
        assert re.search(r"Source: `(specs|openspec)/", text)


def test_openspec_change_becomes_a_proposed_feature(plan_run, workspace_dir, openspec):
    new, _ = applied(plan_run, workspace_dir, openspec, *PEOPLE)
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


def test_ids_follow_existing_records(plan_run, workspace_dir, spec_kit):
    folder = workspace_dir / "features" / "netlens"
    text = (folder / "0031-latency-graph.md").read_text()
    (folder / "0032-other.md").write_text(re.sub(r"id: .*0031.*", "id: 0032", text, count=1))
    patch, _ = plan_run(spec_kit, *PEOPLE)
    assert "b/features/netlens/0033-001-scan-history.md" in patch
    apply_patch(workspace_dir, patch)
    again, _ = plan_run(spec_kit, *PEOPLE)
    assert "b/features/netlens/0034-" in again and "b/tasks/netlens/0045-" in again


def test_a_project_without_records_starts_at_one(plan_run, spec_kit):
    patch, _ = plan_run(spec_kit, project="fresh")
    assert "b/features/fresh/0001-001-scan-history.md" in patch


def test_long_lists_are_cut_out_loud_and_long_groups_are_split(plan_run, workspace_dir, spec_kit):
    rows = "\n".join(f"- **FR-{n:03}**: Rule {n}." for n in range(1, 26))
    (spec_kit / SPEC / "spec.md").write_text(
        f"# Feature Specification: Many\n\n## Requirements\n\n{rows}\n- **FR-001**: Again.\n"
    )
    boxes = "\n".join(f"- [x] T{n:03} Do step {n}" for n in range(1, 46))
    (spec_kit / SPEC / "tasks.md").write_text(
        f"# Tasks\n\n## Build\n\n{boxes}\n- [ ] T001 Do step 1"
    )
    new, err = applied(plan_run, workspace_dir, spec_kit, *PEOPLE)
    tasks = [fields(new[name]) for name in sorted(new) if name.startswith("tasks/")]
    assert [len(task["acceptance"]) for task in tasks] == [20, 20, 5]
    assert tasks[2]["title"] == "001-scan-history: Build (3 of 3)"
    assert "FR-021: over the 20-item limit" in err and "FR-025: " in err
    assert "FR-001: the id is repeated" in err
    assert "task item: the group repeats it" in err


def test_format_is_detected_or_named(plan_run, spec_kit, openspec, tmp_path):
    shutil.copytree(openspec / "openspec", spec_kit / "openspec")
    assert "--from" in plan_run(spec_kit, status=2)[1]
    assert "add-scan-export" in plan_run(spec_kit, "--from", "openspec")[0]
    assert "001-scan-history" in plan_run(spec_kit, "--from", "spec-kit")[0]
    (tmp_path / "empty").mkdir()
    assert "specs or openspec" in plan_run(tmp_path / "empty", status=2)[1]


def test_quoted_user_description_is_unwrapped(plan_run, spec_kit):
    spec = spec_kit / SPEC / "spec.md"
    spec.write_text(spec.read_text().replace('User description: "Keep', '"User description: Keep'))
    assert "problem: Keep past scans" in plan_run(spec_kit)[0]


def test_change_title_and_long_why(plan_run, openspec):
    proposal = openspec / CHANGE / "proposal.md"
    long = "word " * 150
    proposal.write_text(f"# Change: Export scans\n\n## Why\n\n{long}\n\n{long}\n\nShort end.\n")
    patch, err = plan_run(openspec)
    assert "title: Export scans" in patch and "Short end" not in patch
    assert err.count('"Why": text: it does not fit') == 2


def test_long_or_unsafe_titles_fall_back_to_the_folder(plan_run, spec_kit):
    path = spec_kit / SPEC
    spec, tasks = path / "spec.md", path / "tasks.md"
    spec.write_text(spec.read_text().replace("Scan History", "at build.example.org", 1))
    tasks.write_text(f"## {'x ' * 600}\n\n- [ ] T1 One\n")
    patch, err = plan_run(spec_kit, *PEOPLE)
    assert "title: 001-scan-history\n" in patch and "title: '001-scan-history: Tasks'" in patch
    assert "title: the redaction check" in err and "group title: " in err


def _acceptance(plan_run, workspace_dir, spec_kit, body):
    (spec_kit / SPEC / "spec.md").write_text(f"# T\n\n{body}\n")
    records, err = applied(plan_run, workspace_dir, spec_kit)
    items = [item for text in records.values() for item in fields(text)["acceptance"]]
    return {item["id"]: item["text"] for item in items}, err


@pytest.mark.parametrize(
    "item",
    [
        "**FR-001**: Keep scans",
        "**FR-001:** Keep scans",
        "**FR-001** Keep scans",
        "**FR-001**:Keep scans",
        "*FR-001*: Keep scans",
        "FR-001: Keep scans",
        "FR-001 Keep scans",
    ],
)
def test_requirement_id_styles_are_read(plan_run, workspace_dir, spec_kit, item):
    accepted, err = _acceptance(plan_run, workspace_dir, spec_kit, f"## Requirements\n\n- {item}")
    assert accepted == {"FR-001": "Keep scans"}
    assert "FR-001" not in err and "cannot be read" not in err


@pytest.mark.parametrize(
    "item",
    [
        "**FR-001.1**: part",
        "**FR-001.1:** part",
        "FR-001.1: part",
        "**FR-001**.1: part",
        "**FR-001_a**: part",
        "**FR-001/2**: part",
        "**FR-001 [P1]**: part",
        "**FR-001, FR-002**: part",
        "**FR-001: part**",
        "**FR-1-2-3-4**: part",
        "**FR-00000000000000001**: part",
        "FR-001:** part",
        "**FR-001**",
        "**FR-001**:",
        "**FR-001:**",
        "FR-001",
        "FR-001:",
        "SC-010",
        "**SC-010**: **",
    ],
)
def test_an_unreadable_requirement_id_is_listed_and_not_changed(
    plan_run, workspace_dir, spec_kit, item
):
    """A shortened id or text made of leftover markup would misstate the source."""
    accepted, err = _acceptance(
        plan_run, workspace_dir, spec_kit, f"## Requirements\n\n- **FR-900**: Keep\n- {item}"
    )
    assert accepted == {"FR-900": "Keep"}
    assert f"{SPEC}/spec.md:6: the requirement has no text or its id cannot be read" in err


def test_a_dotted_story_number_is_not_shortened(plan_run, workspace_dir, spec_kit):
    given = "1. **Given** a scan, **Then** it is kept"
    accepted, err = _acceptance(
        plan_run,
        workspace_dir,
        spec_kit,
        f"### User Story 1. Keep\n\n{given}\n\n### User Story 1.2 - Part\n\n{given}",
    )
    assert list(accepted) == ["US1-1"]
    assert '"User Story 1.2 - Part": 1 block with no matching field' in err
