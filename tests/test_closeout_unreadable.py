"""A file that is there but cannot be read is never reported as added, dropped or deleted."""

import pytest

from closeout_support import (
    DECISION,
    FEATURE,
    TASK,
    approved_history,
    closeout,
    closeout_text,
    commit,
    edit,
    git,
    line,
    link,
    record,
)

M3, F31, F32 = "milestone:netlens/m3", "feature:netlens/0031", "feature:netlens/0032"
T42 = "task:netlens/0042"
SECOND = "features/netlens/0032-second.md"
NOT_KNOWN = "not known whether it was in the approved plan"


def second_feature(workspace) -> None:
    """Add feature 0032 to the milestone, linked to the same Decision."""
    text = (workspace / FEATURE).read_text().replace("0031", "0032")
    (workspace / SECOND).write_text(text)


def approve_with_broken(workspace, name, old, new) -> str:
    """Commit the approval while one file is invalid, then repair it. Returns the approval."""
    good = (workspace / name).read_text()
    edit(workspace, name, old, new)
    git(workspace, "init", "-q", "-b", "main")
    oid = commit(workspace, "docs: approve with an invalid file")
    (workspace / name).write_text(good)
    commit(workspace, "docs: repair it")
    return oid


def test_a_task_unreadable_in_the_approved_commit_is_not_added(workspace_dir, capsys):
    link(workspace_dir)
    oid = approve_with_broken(workspace_dir, TASK, "status: ready", "status: doing")
    edit(workspace_dir, TASK, "once per second", "once per hour")
    data = closeout(capsys, workspace_dir)
    assert record(data, M3)["approval"]["commit"] == oid
    row = record(data, T42)
    assert (row["scope"], row["approval"]) == ("unknown", None)
    assert "could not be read" in row["reason"]
    assert line(row, "acceptance 1")["wording"] == "no-approved-version"
    assert (data["unreadable_approved"], data["omitted"]) == ([], {})
    text = closeout_text(capsys, workspace_dir).out
    assert "added" not in text and "it was not in the approved plan" not in text


@pytest.mark.parametrize("linked", [True, False])
def test_a_feature_unreadable_in_the_approved_commit_is_not_added(workspace_dir, capsys, linked):
    link(workspace_dir)
    second_feature(workspace_dir)
    approve_with_broken(workspace_dir, SECOND, "status: planned", "status: doing")
    if not linked:  # then only the version that cannot be read may have named the Decision
        edit(workspace_dir, SECOND, "decisions: [decision:0012]\n", "")
        edit(workspace_dir, SECOND, "status: planned", "status: proposed")
    data = closeout(capsys, workspace_dir)
    assert record(data, F31)["scope"] == "planned"
    row = record(data, F32)
    assert (row["scope"], row["approval"]) == ("unknown", None)
    assert "could not be read" in row["reason"]


def test_a_feature_with_a_later_approval_says_why_its_scope_is_unknown(workspace_dir, capsys):
    link(workspace_dir)
    second_feature(workspace_dir)
    approve_with_broken(workspace_dir, SECOND, "status: planned", "status: doing")
    edit(workspace_dir, DECISION, "decided_on: 2026-11-21", "decided_on: 2026-12-02")
    later = commit(workspace_dir, "docs: approve again")
    row = record(closeout(capsys, workspace_dir), F32)
    assert (row["scope"], row["approval"]["commit"]) == ("unknown", later)
    assert line(row, "title")["wording"] == "unchanged"
    assert NOT_KNOWN in closeout_text(capsys, workspace_dir).out


def test_an_unreadable_approved_record_that_left_is_named(workspace_dir, capsys):
    link(workspace_dir)
    approve_with_broken(workspace_dir, TASK, "status: ready", "status: doing")
    (workspace_dir / TASK).unlink()
    data = closeout(capsys, workspace_dir)
    assert data["unreadable_approved"] == [T42]
    assert T42 not in {row["ref"] for row in data["records"]}
    text = closeout_text(capsys, workspace_dir).out
    assert any(NOT_KNOWN in row and T42 in row for row in text.splitlines())


@pytest.mark.parametrize(("name", "ref"), [(TASK, T42), (FEATURE, F31)])
def test_a_record_that_cannot_be_read_now_is_not_dropped(workspace_dir, capsys, name, ref):
    oid = approved_history(workspace_dir)
    (workspace_dir / name).write_text("not a record\n")
    data = closeout(capsys, workspace_dir, status=1)
    row = record(data, ref)
    assert (row["scope"], row["revision"], row["lines"]) == ("unknown", None, [])
    assert row["approval"]["commit"] == oid
    assert "workspace errors" in row["reason"]
    text = closeout_text(capsys, workspace_dir, status=1).out
    assert "no longer exists" not in text and "dropped" not in text


def test_a_folder_that_cannot_be_read_now_drops_nothing(workspace_dir, tmp_path, capsys):
    approved_history(workspace_dir)
    folder = workspace_dir / "tasks/netlens"
    folder.rename(tmp_path / "moved")
    folder.symlink_to(tmp_path / "moved")
    assert record(closeout(capsys, workspace_dir, status=1), T42)["scope"] == "unknown"


def test_an_error_in_another_record_hides_nothing(workspace_dir, capsys):
    approved_history(workspace_dir)
    (workspace_dir / TASK).unlink()
    (workspace_dir / "tasks/netlens/0099-bad.md").write_text("not a record\n")
    row = record(closeout(capsys, workspace_dir, status=1), T42)
    assert (row["scope"], line(row, "title")["wording"]) == ("dropped", "removed")


def test_parallel_approvals_do_not_blame_an_unreadable_file(workspace_dir, capsys):
    """Without an approved milestone the scope is unknown for another reason."""
    approved_history(workspace_dir)
    git(workspace_dir, "checkout", "-q", "-b", "other", "HEAD~1")
    edit(workspace_dir, DECISION, "status: proposed", "status: approved")
    edit(workspace_dir, DECISION, "decided_on: 2026-11-21", "decided_on: 2026-12-02")
    commit(workspace_dir, "docs: approve on a branch")
    git(workspace_dir, "merge", "-q", "-X", "ours", "-m", "merge", "main")
    edit(workspace_dir, DECISION, "decided_on: 2026-12-02", "decided_on: 2026-12-03")
    commit(workspace_dir, "docs: approve after the merge")
    data = closeout(capsys, workspace_dir)
    assert record(data, M3)["approval"] is None and record(data, F31)["approval"]
    assert NOT_KNOWN not in closeout_text(capsys, workspace_dir).out
