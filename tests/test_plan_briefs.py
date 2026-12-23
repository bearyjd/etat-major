"""An imported feature never stops the project's research brief from being written."""

import pytest

from etat_major.research_brief import BRIEF_TYPES, project_brief_text
from plan_support import CHANGE, SPEC, applied, fields

LONG = "add-tool-command-surface-capabilities"


def _title(plan_run, workspace_dir, folder):
    """Import one feature, check every project brief, and return its title and the list."""
    new, err = applied(plan_run, workspace_dir, folder)
    [title] = [fields(text)["title"] for name, text in new.items() if name.startswith("features/")]
    for brief_type in BRIEF_TYPES:
        brief = project_brief_text(workspace_dir, "netlens", brief_type=brief_type)
        assert f"- [proposed] {title}\n" in brief
    return title, err


@pytest.mark.parametrize(
    "heading",
    ["Split tasks.py into modules", f"Do {LONG}", "Move src/history/export/schema/tables/all"],
)
def test_a_heading_a_brief_refuses_is_listed(plan_run, workspace_dir, spec_kit, heading):
    spec = spec_kit / SPEC / "spec.md"
    spec.write_text(f"# Feature Specification: {heading}\n\n## Requirements\n\n- **FR-001**: a\n")
    title, err = _title(plan_run, workspace_dir, spec_kit)
    assert title == "001-scan-history"
    assert f"{SPEC}/spec.md:1: title: the redaction check found" in err


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        (LONG, "add tool command surface capabilities"),
        ("split-tasks.py", "split tasks py"),
        ("a" * 40, "Imported feature"),
    ],
)
@pytest.mark.parametrize("heading", ["", "# Proposal\n\n", "# Split tasks.py\n\n"])
def test_a_folder_name_a_brief_refuses_is_reworded_and_listed(
    plan_run, workspace_dir, openspec, name, expected, heading
):
    folder = (openspec / CHANGE).rename(openspec / "openspec" / "changes" / name)
    (folder / "proposal.md").write_text(f"{heading}## Why\n\nPeople ask.\n")
    title, err = _title(plan_run, workspace_dir, openspec)
    assert title == expected
    assert (
        f"openspec/changes/{name}/proposal.md: folder name: a research brief would refuse it, "
        f'so the title is "{expected}"'
    ) in err


def test_a_spec_kit_folder_name_is_reworded_too(plan_run, workspace_dir, spec_kit):
    folder = (spec_kit / SPEC).rename(spec_kit / "specs" / "001-keep-history-of-every-single-scan")
    (folder / "spec.md").write_text("## Requirements\n\n- **FR-001**: a\n")
    title, _ = _title(plan_run, workspace_dir, spec_kit)
    assert title == "001 keep history of every single scan"


def test_a_reworded_title_does_not_hide_why_nothing_was_imported(plan_run, spec_kit, openspec):
    (spec_kit / SPEC / "spec.md").write_text("# Split tasks.py\n\nText.\n")
    err = plan_run(spec_kit, status=2)[1]
    assert "spec.md: no requirement, success criterion or acceptance scenario to import" in err
    folder = (openspec / CHANGE).rename(openspec / "openspec" / "changes" / LONG)
    (folder / "proposal.md").write_text("# Split tasks.py\n\nText.\n")
    for spec in folder.rglob("spec.md"):
        spec.unlink()
    err = plan_run(openspec, status=2)[1]
    assert "proposal.md: no Why, What Changes or requirement to import" in err
