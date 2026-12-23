"""After a merge, the commits that changed the folder are not all changes of one Decision.

The first two tests fail without Git's simplified history of the one Decision. The next two fail
if a merge that took over a version counts as a change.
"""

import pytest

from closeout_support import (
    DECISION,
    FEATURE,
    MILESTONE,
    OUTCOME,
    approved_history,
    closeout,
    commit,
    edit,
    git,
    link,
    record,
)
from etat_major import closeout_commits

M3, F31 = "milestone:netlens/m3", "feature:netlens/0031"
PROPOSED, APPROVED = "status: proposed", "status: approved"
BROKEN = "---\nbroken: [\n"
IN_M3 = "milestones: [milestone:netlens/m3]\n"


@pytest.fixture
def decision(workspace_dir):
    """Start a history, and return the text of the approved Decision."""
    link(workspace_dir)
    git(workspace_dir, "init", "-q", "-b", "main")
    return (workspace_dir / DECISION).read_text()


def write(workspace, text: str, message: str) -> str:
    (workspace / DECISION).write_text(text)
    return commit(workspace, message)


def change_another(workspace, decision: str) -> None:
    """Change a second Decision on main, so a later merge joins two changes of the folder."""
    git(workspace, "checkout", "-q", "main")
    other = decision.replace("0012", "1100").replace("[feature:netlens/0031]", "[]")
    (workspace / "decisions/1100-extra.md").write_text(other)
    commit(workspace, "docs: record another decision")


def test_a_parent_that_did_not_change_the_decision_does_not_count(workspace_dir, capsys, decision):
    write(workspace_dir, BROKEN, "docs: a file that cannot be read")
    git(workspace_dir, "checkout", "-q", "-b", "y")
    write(workspace_dir, decision.replace(APPROVED, PROPOSED), "docs: repair it")
    change_another(workspace_dir, decision)
    git(workspace_dir, "merge", "-q", "--no-ff", "--no-commit", "y")
    merged = write(workspace_dir, decision, "merge and approve")
    data = closeout(capsys, workspace_dir)
    assert record(data, F31)["approval"]["commit"] == merged


def test_a_merge_with_its_own_text_can_approve_again(workspace_dir, capsys, decision):
    """Only the parent whose approval the branch replaced has the same `decided_on`."""
    write(workspace_dir, decision, "docs: approve")
    git(workspace_dir, "checkout", "-q", "-b", "y")
    later = decision.replace("decided_on: 2026-11-21", "decided_on: 2026-12-02")
    write(workspace_dir, later, "docs: approve again")
    change_another(workspace_dir, decision)
    git(workspace_dir, "merge", "-q", "--no-ff", "--no-commit", "y")
    merged = write(workspace_dir, f"{decision}\nEdited\n", "merge and go back")
    data = closeout(capsys, workspace_dir)
    assert record(data, F31)["approval"]["commit"] == merged


def test_a_merge_that_only_takes_over_an_unreadable_version_does_not_count(
    workspace_dir, capsys, decision
):
    """The feature is in the milestone at the merge, but not where the version was recorded."""
    feature = workspace_dir / FEATURE
    text = feature.read_text()
    edit(workspace_dir, FEATURE, IN_M3, "")
    write(workspace_dir, decision.replace(APPROVED, PROPOSED), "docs: propose")
    git(workspace_dir, "checkout", "-q", "-b", "y")
    write(workspace_dir, BROKEN, "docs: break it")
    git(workspace_dir, "checkout", "-q", "main")
    feature.write_text(text)
    change_another(workspace_dir, decision)
    git(workspace_dir, "merge", "-q", "--no-ff", "-m", "merge", "y")
    write(workspace_dir, decision.replace(APPROVED, PROPOSED), "docs: repair it")
    approved = write(workspace_dir, decision, "docs: approve")
    data = closeout(capsys, workspace_dir)
    assert record(data, M3)["approval"]["commit"] == approved


def test_a_merge_does_not_count_for_the_version_limit(workspace_dir, capsys, monkeypatch, decision):
    write(workspace_dir, decision.replace(APPROVED, PROPOSED), "docs: propose")
    git(workspace_dir, "checkout", "-q", "-b", "y")
    approved = write(workspace_dir, decision, "docs: approve")
    change_another(workspace_dir, decision)
    git(workspace_dir, "merge", "-q", "--no-ff", "-m", "merge", "y")
    monkeypatch.setattr(closeout_commits, "MAX_VERSIONS", 2)
    data = closeout(capsys, workspace_dir)
    assert record(data, F31)["approval"]["commit"] == approved


@pytest.mark.parametrize("keep", ["ours", "edited"])
def test_a_merge_that_restores_or_edits_a_decision(workspace_dir, capsys, keep):
    first = approved_history(workspace_dir)
    git(workspace_dir, "checkout", "-q", "-b", "y")
    edit(workspace_dir, DECISION, "decided_on: 2026-11-21", "decided_on: 2026-12-02")
    again = commit(workspace_dir, "docs: approve again")
    git(workspace_dir, "checkout", "-q", "main")
    edit(workspace_dir, MILESTONE, OUTCOME, "Edited")
    commit(workspace_dir, "docs: edit it")
    git(workspace_dir, "merge", "-q", "--no-ff", "--no-commit", "y")
    if keep == "ours":
        edit(workspace_dir, DECISION, "decided_on: 2026-12-02", "decided_on: 2026-11-21")
    else:
        edit(workspace_dir, DECISION, "decided_on: 2026-12-02", "decided_on: 2026-12-03")
    merged = commit(workspace_dir, "merge")
    data = closeout(capsys, workspace_dir)
    assert record(data, M3)["approval"]["commit"] == first
    assert record(data, F31)["approval"]["commit"] == {"ours": again, "edited": merged}[keep]
