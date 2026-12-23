"""Shared constants and helpers for the plan import tests. The fixtures are in conftest."""

from pathlib import Path

from etat_major.taskfile import split_frontmatter
from etat_major.workspace import load_workspace
from patch_support import apply_patch

PLANS = Path(__file__).parent / "fixtures" / "plans"
SPEC = "specs/001-scan-history"
CHANGE = "openspec/changes/add-scan-export"
PEOPLE = ("--owner", "maintainer", "--initiative", "networking")


def tree(root):
    return {p: p.read_bytes() for p in Path(root).rglob("*") if p.is_file()}


def applied(plan_run, workspace, folder, *extra):
    """Apply the printed patch, check the workspace, and return the new records."""
    before, source = tree(workspace), tree(folder)
    patch, err = plan_run(folder, *extra)
    assert tree(workspace) == before and tree(folder) == source
    apply_patch(workspace, patch)
    loaded = load_workspace(workspace, validate_all=True)
    assert loaded.issues == ()
    old = {p.relative_to(workspace).as_posix() for p in before}
    new = {p.relative_to(workspace).as_posix(): p.read_text() for p in workspace.rglob("*.md")}
    return {name: text for name, text in new.items() if name not in old}, err


def fields(text):
    return split_frontmatter(text, Path("record.md"))[0]
