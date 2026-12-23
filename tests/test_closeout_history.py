"""The approved version comes from all of Git history, not from the links and files of today."""

import pytest

from closeout_support import (
    DECISION,
    FEATURE,
    MILESTONE,
    OUTCOME,
    TASK,
    approved_history,
    closeout,
    closeout_text,
    commit,
    edit,
    evidence,
    git,
    line,
    link,
    merged_pr,
    record,
)

M3, F31, F32 = "milestone:netlens/m3", "feature:netlens/0031", "feature:netlens/0032"
SECOND = "features/netlens/0032-second.md"
SECOND_DECISION = "decisions/0014-second.md"
EDITED = "Edited after the first approval"
REF = "features: [feature:netlens/0031]\n"


def approve_second(workspace) -> str:
    """Approve feature 0032 of the same milestone with its own Decision."""
    feature = (workspace / FEATURE).read_text().replace("0031", "0032").replace("0012", "0014")
    (workspace / SECOND).write_text(feature)
    decision = (workspace / DECISION).read_text().replace("0012", "0014").replace("0031", "0032")
    decision = decision.replace("status: proposed", "status: approved")
    (workspace / SECOND_DECISION).write_text(decision)
    return commit(workspace, "docs: approve a second feature")


@pytest.fixture
def edited(workspace_dir):
    """Approve 0031, edit the milestone, then approve 0032. Returns both approval commits."""
    first = approved_history(workspace_dir)
    edit(workspace_dir, MILESTONE, OUTCOME, EDITED)
    return workspace_dir, first, approve_second(workspace_dir)


def assert_first_approval(data, oid):
    row = record(data, M3)
    assert (row["approval"]["commit"], row["approval"]["decision"]) == (oid, "decision:0012")
    outcome = line(row, "outcome")
    assert (outcome["wording"], outcome["approved"], outcome["now"]) == ("changed", OUTCOME, EDITED)


def drop_feature(workspace):
    (workspace / FEATURE).unlink()
    edit(workspace, DECISION, REF, "")


def test_deleting_the_first_feature_does_not_hide_an_edit(edited, capsys):
    workspace, first, _ = edited
    drop_feature(workspace)
    commit(workspace, "docs: drop it")
    data = closeout(capsys, workspace)
    assert_first_approval(data, first)
    row = record(data, F31)
    assert (row["scope"], row["approval"]["decision"]) == ("dropped", "decision:0012")
    assert line(row, "title")["wording"] == "removed"


def test_deleting_the_decision_too_does_not_hide_an_edit(edited, capsys):
    workspace, first, _ = edited
    drop_feature(workspace)
    (workspace / DECISION).unlink()
    commit(workspace, "docs: drop both")
    assert_first_approval(closeout(capsys, workspace), first)


def test_deleting_the_only_feature_keeps_its_approval(workspace_dir, capsys):
    first = approved_history(workspace_dir)
    edit(workspace_dir, MILESTONE, OUTCOME, EDITED)
    drop_feature(workspace_dir)
    commit(workspace_dir, "docs: drop it")
    data = closeout(capsys, workspace_dir)
    assert_first_approval(data, first)
    assert record(data, F31)["scope"] == "dropped"


def test_a_feature_moved_out_and_approved_again_still_counts(workspace_dir, capsys):
    first = approved_history(workspace_dir)
    edit(workspace_dir, MILESTONE, OUTCOME, EDITED)
    edit(workspace_dir, FEATURE, "milestones: [milestone:netlens/m3]\n", "")
    edit(workspace_dir, DECISION, "decided_on: 2026-11-21", "decided_on: 2026-12-02")
    again = commit(workspace_dir, "docs: move it out")
    data = closeout(capsys, workspace_dir)
    assert_first_approval(data, first)
    row = record(data, F31)
    assert (row["scope"], row["approval"]["commit"]) == ("dropped", again)


def test_approving_the_first_feature_again_does_not_hide_an_edit(edited, capsys):
    workspace, first, _ = edited
    edit(workspace, DECISION, "decided_on: 2026-11-21", "decided_on: 2026-12-02")
    commit(workspace, "docs: approve again")
    assert_first_approval(closeout(capsys, workspace), first)


def test_removing_the_link_keeps_the_recorded_approval(edited, capsys):
    workspace, first, _ = edited
    edit(workspace, DECISION, REF, "")
    edit(workspace, FEATURE, "decisions: [decision:0012]\n", "")
    commit(workspace, "docs: unlink")
    data = closeout(capsys, workspace, status=1)
    assert_first_approval(data, first)
    assert record(data, F31)["approval"]["commit"] == first


def test_a_feature_that_came_and_went_after_the_first_approval_is_named(edited, capsys):
    workspace, first, later = edited
    (workspace / SECOND).unlink()
    (workspace / SECOND_DECISION).unlink()
    commit(workspace, "docs: drop the second feature")
    data = closeout(capsys, workspace)
    assert_first_approval(data, first)
    row = record(data, F32)
    assert (row["scope"], row["approval"]["commit"]) == ("left", later)
    text = closeout_text(capsys, workspace).out
    assert f"{F32}  not in the approved plan or in the milestone now" in text
    assert "dropped" not in text


def test_a_feature_moved_out_after_a_later_approval_was_never_dropped(edited, capsys):
    """The approved plan is the first approval, and the second feature was not in it."""
    workspace, first, _ = edited
    edit(workspace, SECOND, "milestones: [milestone:netlens/m3]\n", "")
    commit(workspace, "docs: move the second feature out")
    data = closeout(capsys, workspace)
    assert_first_approval(data, first)
    assert (record(data, F32)["scope"], record(data, F31)["scope"]) == ("left", "planned")


def test_a_planned_feature_without_an_approval_borrows_none(workspace_dir, capsys):
    text = (workspace_dir / FEATURE).read_text().replace("0031", "0033")
    text = text.replace("decisions: [decision:0012]\n", "milestones: [milestone:netlens/m3]\n")
    extra = workspace_dir / "features/netlens/0033-idea.md"
    extra.write_text(text.replace("status: planned", "status: proposed"))
    approved_history(workspace_dir)
    extra.unlink()
    row = record(closeout(capsys, workspace_dir), "feature:netlens/0033")
    assert (row["scope"], row["approval"]) == ("dropped", None)
    assert "no commit records" in row["reason"]


def test_a_feature_planned_after_its_approval_gets_a_true_reason(workspace_dir, capsys):
    """Approve first, then plan: the feature has an approved version and the milestone has none."""
    git(workspace_dir, "init", "-q", "-b", "main")
    first = commit(workspace_dir, "docs: approve")
    link(workspace_dir)
    commit(workspace_dir, "docs: plan it")
    edit(workspace_dir, MILESTONE, OUTCOME, EDITED)
    data = closeout(capsys, workspace_dir)
    assert record(data, F31)["approval"]["commit"] == first
    for ref in (M3, "task:netlens/0042"):
        row = record(data, ref)
        assert row["approval"] is None
        assert "while that feature was in this milestone" in row["reason"]
        assert {item["wording"] for item in row["lines"]} == {"no-approved-version"}


# Approvals on parallel branches. The parent order of the merge must not decide anything.


def branch_with_approval(workspace) -> str:
    """Approve Decision 0012 on branch `y`, and go back to `main`, where it is proposed."""
    edit(workspace, DECISION, "status: approved", "status: proposed")
    git(workspace, "init", "-q", "-b", "main")
    commit(workspace, "docs: propose")
    git(workspace, "checkout", "-q", "-b", "y")
    edit(workspace, DECISION, "status: proposed", "status: approved")
    oid = commit(workspace, "docs: approve")
    git(workspace, "checkout", "-q", "main")
    return oid


def merge(workspace, into):
    git(workspace, "checkout", "-q", into)
    git(workspace, "merge", "-q", "--no-ff", "-m", "merge", "y" if into == "main" else "main")


@pytest.mark.parametrize("into", ["main", "y"])
def test_parallel_approvals_have_no_earliest_one(workspace_dir, capsys, into):
    link(workspace_dir)
    first = branch_with_approval(workspace_dir)
    edit(workspace_dir, MILESTONE, OUTCOME, EDITED)
    commit(workspace_dir, "docs: edit it")
    second = approve_second(workspace_dir)
    merge(workspace_dir, into)
    data = closeout(capsys, workspace_dir)
    for ref in (M3, "task:netlens/0042"):
        row = record(data, ref)
        assert row["approval"] is None and "parallel branches" in row["reason"]
        assert {item["wording"] for item in row["lines"]} == {"no-approved-version"}
    # Each feature has one approval, so the features are still compared.
    assert record(data, F31)["approval"]["commit"] == first
    assert record(data, F32)["approval"]["commit"] == second


@pytest.mark.parametrize("into", ["main", "y"])
def test_without_an_approved_version_nothing_reads_dropped(workspace_dir, capsys, into):
    link(workspace_dir)
    branch_with_approval(workspace_dir)
    approve_second(workspace_dir)
    merge(workspace_dir, into)
    edit(workspace_dir, SECOND, "milestones: [milestone:netlens/m3]\n", "")
    data = closeout(capsys, workspace_dir)
    assert record(data, M3)["approval"] is None
    assert {row["scope"] for row in data["records"]} == {"unknown"}
    assert "dropped" not in closeout_text(capsys, workspace_dir).out


@pytest.mark.parametrize("into", ["main", "y"])
def test_parallel_approvals_have_no_newest_one_until_a_later_approval(workspace_dir, capsys, into):
    link(workspace_dir)
    both = "decisions: [decision:0012, decision:0014]"
    edit(workspace_dir, FEATURE, "decisions: [decision:0012]", both)
    text = (workspace_dir / DECISION).read_text().replace("0012", "0014")
    (workspace_dir / SECOND_DECISION).write_text(
        text.replace("status: approved", "status: proposed")
    )
    branch_with_approval(workspace_dir)
    edit(workspace_dir, FEATURE, "once per second.", "every five seconds.")
    (workspace_dir / SECOND_DECISION).write_text(text)
    commit(workspace_dir, "docs: approve other wording")
    merge(workspace_dir, into)
    row = record(closeout(capsys, workspace_dir), F31)
    assert row["approval"] is None and "parallel branches" in row["reason"]
    assert line(row, "acceptance a1")["wording"] == "no-approved-version"
    # An approval that contains both is the newest, whatever came before.
    edit(workspace_dir, DECISION, "decided_on: 2026-11-21", "decided_on: 2026-12-02")
    again = commit(workspace_dir, "docs: approve the merged wording")
    data = closeout(capsys, workspace_dir)
    assert record(data, F31)["approval"]["commit"] == again
    assert "parallel branches" in record(data, M3)["reason"]


@pytest.mark.parametrize("into", ["main", "y"])
def test_an_approval_before_the_branches_is_the_earliest(workspace_dir, capsys, into):
    first = approved_history(workspace_dir)
    git(workspace_dir, "checkout", "-q", "-b", "y")
    edit(workspace_dir, DECISION, "decided_on: 2026-11-21", "decided_on: 2026-12-02")
    commit(workspace_dir, "docs: approve again")
    git(workspace_dir, "checkout", "-q", "main")
    edit(workspace_dir, MILESTONE, OUTCOME, EDITED)
    approve_second(workspace_dir)
    merge(workspace_dir, into)
    assert_first_approval(closeout(capsys, workspace_dir), first)


@pytest.mark.parametrize("into", ["main", "y"])
def test_an_unreadable_version_on_a_parallel_branch_is_not_ignored(workspace_dir, capsys, into):
    approved_history(workspace_dir)
    git(workspace_dir, "checkout", "-q", "-b", "y")
    break_and_restore(workspace_dir, DECISION)
    git(workspace_dir, "checkout", "-q", "main")
    edit(workspace_dir, FEATURE, "once per second.", "every five seconds.")
    text = (workspace_dir / DECISION).read_text().replace("0012", "0014")
    (workspace_dir / SECOND_DECISION).write_text(text)
    commit(workspace_dir, "docs: approve with a second decision")
    merge(workspace_dir, into)
    row = record(closeout(capsys, workspace_dir), F31)
    assert row["approval"] is None and "could not be read" in row["reason"]


# Versions that cannot be read.


def break_and_restore(workspace, name):
    text = (workspace / name).read_text()
    (workspace / name).write_text("not a record\n")
    commit(workspace, "docs: break it")
    (workspace / name).write_text(text)
    commit(workspace, "docs: restore it")


def test_a_version_broken_after_the_first_approval_does_not_move_it(edited, capsys):
    workspace, first, _ = edited
    break_and_restore(workspace, DECISION)
    data = closeout(capsys, workspace)
    assert_first_approval(data, first)
    # The restored file may hold a new approval of the feature, so that one is not guessed.
    assert record(data, F31)["approval"] is None
    assert "could not be read" in record(data, F31)["reason"]


@pytest.mark.parametrize("name", [DECISION, FEATURE, MILESTONE])
def test_no_later_version_stands_in_for_a_first_one_that_cannot_be_read(
    workspace_dir, capsys, name
):
    link(workspace_dir)
    good = (workspace_dir / name).read_text()
    git(workspace_dir, "init", "-q", "-b", "main")
    (workspace_dir / name).write_text("not a record\n")
    commit(workspace_dir, "docs: approve with a broken file")
    (workspace_dir / name).write_text(good)
    commit(workspace_dir, "docs: repair it")
    edit(workspace_dir, MILESTONE, OUTCOME, EDITED)
    later = approve_second(workspace_dir)
    data = closeout(capsys, workspace_dir)
    row = record(data, M3)
    assert row["approval"] is None and "could not be read" in row["reason"]
    assert {item["wording"] for item in row["lines"]} == {"no-approved-version"}
    assert record(data, F32)["approval"]["commit"] == later


def test_a_link_in_place_of_the_decision_is_not_followed(edited, capsys):
    workspace, first, _ = edited
    text = (workspace / DECISION).read_text()
    (workspace / DECISION).unlink()
    (workspace / DECISION).symlink_to("0014-second.md")
    commit(workspace, "docs: link it")
    (workspace / DECISION).unlink()
    (workspace / DECISION).write_text(text)
    commit(workspace, "docs: restore it")
    data = closeout(capsys, workspace)
    assert_first_approval(data, first)
    assert "could not be read" in record(data, F31)["reason"]


def test_a_root_commit_counts_whatever_the_repository_configures(workspace_dir, capsys):
    link(workspace_dir)
    git(workspace_dir, "init", "-q", "-b", "main")
    git(workspace_dir, "config", "log.showRoot", "false")
    first = commit(workspace_dir, "docs: approve")
    edit(workspace_dir, MILESTONE, OUTCOME, EDITED)
    commit(workspace_dir, "docs: edit it")
    assert_first_approval(closeout(capsys, workspace_dir), first)


# A feature needs a `verified` or `released` state, not only some recorded evidence.


@pytest.mark.parametrize(
    ("task_accepted", "feature_accepted", "checked", "expected"),
    [
        (False, False, True, "unverified"),
        (True, False, True, "unverified"),
        (True, True, False, "unverified"),
        (True, True, True, "delivered"),
    ],
)
def test_a_feature_is_delivered_only_when_verified(
    workspace_dir, tmp_path, capsys, task_accepted, feature_accepted, checked, expected
):
    oid = approved_history(workspace_dir)
    accepted = "accepted_by: reviewer\naccepted_on: 2026-12-03\n"
    if task_accepted:
        edit(workspace_dir, TASK, "status: ready\n", f"status: done\n{accepted}")
    if feature_accepted:
        edit(workspace_dir, FEATURE, "status: planned\n", f"status: planned\n{accepted}")
    pull = merged_pr(oid) | {"headRefOid": oid}
    if checked:
        check = {"name": "test", "status": "COMPLETED", "conclusion": "SUCCESS"}
        pull["statusCheckRollup"] = [{"__typename": "CheckRun", "commitOid": oid, **check}]
    row = record(closeout(capsys, workspace_dir, *evidence(tmp_path, workspace_dir, [pull])), F31)
    assert "pr:7" in row["evidence"]
    assert row["delivery"] == expected
    assert (row["state"] == "verified") is (expected == "delivered")
