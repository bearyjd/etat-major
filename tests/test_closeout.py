"""Compare a milestone's approved wording with the wording now and the recorded evidence."""

import shutil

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
    snapshot,
)
from etat_major import closeout as closeout_module
from etat_major import closeout_commits
from etat_major.cli import main
from junit_support import case, suite, write

M3, F31, T41, T42 = (
    "milestone:netlens/m3",
    "feature:netlens/0031",
    "task:netlens/0041",
    "task:netlens/0042",
)


@pytest.fixture
def approved(workspace_dir):
    return workspace_dir, approved_history(workspace_dir)


# 1. Delivered needs recorded evidence; deferred needs a record that says so.


def test_without_evidence_only_recorded_acceptance_reads_delivered(approved, capsys):
    data = closeout(capsys, approved[0])
    assert record(data, T41)["delivery"] == "delivered"
    assert record(data, T41)["evidence"] == ["task:netlens/0041"]
    assert record(data, T42)["delivery"] == "unverified"
    assert record(data, F31)["delivery"] == "unverified"
    assert line(record(data, M3), "checkpoint graph")["delivery"] == "unverified"
    assert {line(record(data, F31), f"acceptance {i}")["delivery"] for i in ("a1", "a2")} == {
        "unverified"
    }


def test_a_merged_pr_proves_its_checkpoint_but_not_the_unaccepted_task(approved, tmp_path, capsys):
    workspace, oid = approved
    data = closeout(capsys, workspace, *evidence(tmp_path, workspace, [merged_pr(oid)]))
    step = line(record(data, M3), "checkpoint graph")
    assert (step["delivery"], step["evidence"]) == ("delivered", ["pr:7"])
    task = record(data, T42)
    assert (task["delivery"], task["state"]) == ("unverified", "review")
    assert "pr:7" in task["evidence"]


@pytest.mark.parametrize(
    ("result", "revision", "expected"),
    [("", "head", "delivered"), ("<failure/>", "head", "unverified"), ("", "a" * 40, "unverified")],
)
def test_an_item_is_delivered_only_by_a_pass_at_the_current_revision(
    approved, tmp_path, capsys, result, revision, expected
):
    workspace, oid = approved
    revision = oid if revision == "head" else revision
    report = write(
        tmp_path / "junit.xml", suite(case("graph", f"{F31}#a1", result=result, revision=revision))
    )
    data = closeout(capsys, workspace, *evidence(tmp_path, workspace), "--junit", report)
    row = record(data, F31)
    assert line(row, "acceptance a1")["delivery"] == expected
    assert bool(line(row, "acceptance a1")["evidence"]) is (expected == "delivered")
    assert line(row, "acceptance a2")["delivery"] == "unverified"
    assert row["delivery"] == "unverified"


def test_deferred_needs_a_postponed_decision_and_keeps_the_approved_wording(approved, capsys):
    workspace, oid = approved
    edit(workspace, DECISION, "status: approved", "status: postponed")
    edit(workspace, FEATURE, "status: planned", "status: proposed")
    edit(workspace, FEATURE, "once per second.", "every five seconds.")
    row = record(closeout(capsys, workspace), F31)
    assert (row["delivery"], row["evidence"]) == ("deferred", ["decision:0012"])
    assert row["approval"]["commit"] == oid
    assert line(row, "acceptance a1")["delivery"] == "deferred"
    assert line(row, "acceptance a1")["wording"] == "changed"


@pytest.mark.parametrize("change", ["blocked", "later", "rejected"])
def test_other_records_do_not_read_deferred(approved, capsys, change):
    workspace, _ = approved
    if change == "blocked":
        edit(workspace, TASK, "status: ready", "status: blocked")
    elif change == "later":
        edit(workspace, MILESTONE, "horizon: now", "horizon: later")
    else:
        edit(workspace, DECISION, "status: approved", "status: rejected")
        edit(workspace, FEATURE, "status: planned", "status: proposed")
    assert '"deferred"' not in str(closeout(capsys, workspace)).replace("'", '"')


# Approved wording beside the wording now.


def test_wording_changes_are_shown_side_by_side(approved, capsys):
    workspace, oid = approved
    edit(workspace, MILESTONE, OUTCOME, "Users can see one round-trip time")
    edit(workspace, FEATURE, "once per second.", "every five seconds.")
    edit(workspace, FEATURE, "  - id: a2\n    text: Graph is covered by an automated test.\n", "")
    commit(workspace, "docs: small fixes")
    data = closeout(capsys, workspace)
    row = record(data, M3)
    assert row["approval"] == {
        "decision": "decision:0012",
        "feature": F31,
        "decided_on": "2026-11-21",
        "commit": oid,
        "committed_on": "2026-12-01",
    }
    outcome = line(row, "outcome")
    assert (outcome["wording"], outcome["approved"], outcome["now"]) == (
        "changed",
        OUTCOME,
        "Users can see one round-trip time",
    )
    assert line(row, "title")["wording"] == "unchanged"
    item = line(record(data, F31), "acceptance a1")
    assert item["approved"] == "Graph updates at least once per second."
    assert item["now"] == "Graph updates at least every five seconds."
    gone = line(record(data, F31), "acceptance a2")
    assert (gone["wording"], gone["now"]) == ("removed", None)
    text = closeout_text(capsys, workspace).out
    assert f"approved  {OUTCOME}" in text and "now       Users can see one" in text


def test_uncommitted_edits_count_as_the_wording_now(approved, capsys):
    workspace, _ = approved
    edit(workspace, TASK, "once per second", "daily")
    row = record(closeout(capsys, workspace), T42)
    assert line(row, "acceptance 1")["wording"] == "changed"


def test_tasks_and_features_that_entered_or_left_the_plan_are_named(approved, capsys):
    workspace, oid = approved
    text = (workspace / TASK).read_text().replace("id: 0042", "id: 0043")
    (workspace / "tasks/netlens/0043-extra.md").write_text(text)
    edit(workspace, "tasks/netlens/0041-record-latency.md", "milestone: m3\n", "")
    edit(workspace, FEATURE, "milestones: [milestone:netlens/m3]\n", "")
    data = closeout(capsys, workspace)
    assert record(data, "task:netlens/0043")["scope"] == "added"
    assert record(data, T42)["scope"] == "planned"
    assert record(data, T41)["scope"] == "dropped"
    assert record(data, F31)["scope"] == "dropped"
    (workspace / FEATURE).unlink()
    edit(workspace, DECISION, "features: [feature:netlens/0031]\n", "")
    data = closeout(capsys, workspace)  # its approval is still in Git history
    assert record(data, M3)["approval"]["commit"] == oid
    assert (record(data, F31)["scope"], record(data, F31)["revision"]) == ("dropped", None)


def test_a_deleted_task_is_shown_as_dropped(approved, capsys):
    workspace, _ = approved
    (workspace / "tasks/netlens/0041-record-latency.md").unlink()
    edit(workspace, TASK, "depends_on: [0041]\n", "")
    row = record(closeout(capsys, workspace), T41)
    assert (row["scope"], row["delivery"]) == ("dropped", "unverified")
    assert line(row, "title")["wording"] == "removed"


def test_the_milestone_is_compared_with_its_earliest_approval(approved, capsys):
    """A later approval of another feature must not hide earlier edits to the milestone."""
    workspace, oid = approved
    edit(workspace, MILESTONE, OUTCOME, "Something else")
    feature = (workspace / FEATURE).read_text().replace("0031", "0032").replace("0012", "0014")
    (workspace / "features/netlens/0032-second.md").write_text(feature)
    decision = (workspace / DECISION).read_text().replace("0012", "0014").replace("0031", "0032")
    (workspace / "decisions/0014-second.md").write_text(decision)
    later = commit(workspace, "docs: approve a second feature")
    data = closeout(capsys, workspace)
    assert record(data, M3)["approval"]["commit"] == oid
    assert line(record(data, M3), "outcome")["wording"] == "changed"
    assert record(data, "feature:netlens/0032")["approval"]["commit"] == later
    assert record(data, "feature:netlens/0032")["scope"] == "added"


def test_a_renamed_decision_keeps_its_approval_commit(approved, capsys):
    workspace, oid = approved
    git(workspace, "mv", DECISION, "decisions/0012-latency.md")
    edit(workspace, MILESTONE, OUTCOME, "Something else")
    commit(workspace, "docs: rename")
    assert record(closeout(capsys, workspace), M3)["approval"]["commit"] == oid


def test_a_new_approval_date_is_a_new_approval(approved, capsys):
    workspace, _ = approved
    edit(workspace, FEATURE, "once per second.", "every five seconds.")
    edit(workspace, DECISION, "decided_on: 2026-11-21", "decided_on: 2026-12-02")
    again = commit(workspace, "docs: approve the new wording")
    row = record(closeout(capsys, workspace), F31)
    assert row["approval"]["commit"] == again
    assert line(row, "acceptance a1")["wording"] == "unchanged"


def test_an_approval_merged_from_a_branch_is_found(workspace_dir, capsys):
    link(workspace_dir)
    edit(workspace_dir, DECISION, "status: approved", "status: proposed")
    git(workspace_dir, "init", "-q", "-b", "main")
    commit(workspace_dir, "docs: propose")
    git(workspace_dir, "checkout", "-q", "-b", "approve")
    edit(workspace_dir, DECISION, "status: proposed", "status: approved")
    oid = commit(workspace_dir, "docs: approve")
    git(workspace_dir, "checkout", "-q", "main")
    edit(workspace_dir, TASK, "status: ready", "status: draft")
    commit(workspace_dir, "docs: other work")
    git(workspace_dir, "merge", "-q", "--no-ff", "-m", "merge", "approve")
    assert record(closeout(capsys, workspace_dir), M3)["approval"]["commit"] == oid


def test_a_workspace_folder_inside_a_repository_is_read(workspace_dir, tmp_path, capsys):
    root = tmp_path / "product"
    nested = root / "plan [v1]"
    root.mkdir()
    shutil.move(workspace_dir, nested)
    link(nested)
    git(root, "init", "-q", "-b", "main")
    oid = commit(root, "docs: approve")
    edit(nested, MILESTONE, OUTCOME, "Something else")
    row = record(closeout(capsys, nested), M3)
    assert row["approval"]["commit"] == oid
    assert line(row, "outcome")["wording"] == "changed"


# 2. No approved version in Git history: say so, compare nothing.


def _assert_not_compared(data, reason):
    for row in data["records"]:
        assert row["approval"] is None and row["scope"] == "unknown"
        assert {item["wording"] for item in row["lines"]} == {"no-approved-version"}
        assert all(item["approved"] is None for item in row["lines"])
    assert reason in record(data, M3)["reason"]


def test_a_workspace_outside_git_has_no_approved_version(workspace_dir, capsys):
    link(workspace_dir)
    _assert_not_compared(closeout(capsys, workspace_dir), "Git history")
    text = closeout_text(capsys, workspace_dir).out
    assert "no approved version" in text and "approved  " not in text


def test_the_plain_demo_milestone_has_no_approved_feature(workspace_dir, capsys):
    git(workspace_dir, "init", "-q", "-b", "main")
    commit(workspace_dir, "docs: demo")
    _assert_not_compared(closeout(capsys, workspace_dir), "no commit records")


def test_an_uncommitted_approval_is_not_in_history(workspace_dir, capsys):
    link(workspace_dir)
    edit(workspace_dir, DECISION, "status: approved", "status: proposed")
    git(workspace_dir, "init", "-q", "-b", "main")
    commit(workspace_dir, "docs: propose")
    edit(workspace_dir, DECISION, "status: proposed", "status: approved")
    _assert_not_compared(closeout(capsys, workspace_dir), "no commit records")


def test_a_link_added_after_the_approval_approves_nothing(workspace_dir, capsys):
    edit(workspace_dir, DECISION, "features: [feature:netlens/0031]\n", "")
    edit(workspace_dir, FEATURE, "decisions: [decision:0012]\n", "")
    git(workspace_dir, "init", "-q", "-b", "main")
    commit(workspace_dir, "docs: approve something general")
    linked = "research: [research:0007]\ndecisions: [decision:0012]\n"
    edit(workspace_dir, FEATURE, "research: [research:0007]\n", linked)
    link(workspace_dir)
    commit(workspace_dir, "docs: link it")
    data = closeout(capsys, workspace_dir)
    _assert_not_compared(data, "no commit records")
    # The Decision is approved and linked now, so the reason must be about the time of approval.
    assert "while the Decision was linked" in record(data, F31)["reason"]


def test_a_shallow_clone_is_not_trusted(approved, tmp_path, capsys):
    workspace, _ = approved
    clone = tmp_path / "shallow"
    git(tmp_path, "clone", "-q", "--depth", "1", f"file://{workspace}", str(clone))
    _assert_not_compared(closeout(capsys, clone), "shallow")


def test_an_unreadable_earlier_decision_is_not_guessed(approved, capsys):
    workspace, _ = approved
    text = (workspace / DECISION).read_text()
    (workspace / DECISION).write_text("not a record\n")
    commit(workspace, "docs: break it")
    (workspace / DECISION).write_text(text)
    commit(workspace, "docs: restore it")
    data = closeout(capsys, workspace)
    assert record(data, F31)["approval"] is None
    assert "could not be read" in record(data, F31)["reason"]


# 4. Skipping blocks nothing; and the command never writes.


def test_drift_and_missing_evidence_do_not_fail_and_nothing_is_written(approved, capsys):
    workspace, _ = approved
    edit(workspace, MILESTONE, OUTCOME, "Something else")
    before = snapshot(workspace)
    out = closeout_text(capsys, workspace).out
    assert "Skipping it is allowed and blocks nothing" in out
    assert "a person's step" in out
    assert closeout(capsys, workspace)["closeout"] == "not-recorded"
    assert snapshot(workspace) == before
    assert main(["workspace", "validate", "--workspace", str(workspace)]) == 0


# Inputs.


def test_an_unknown_milestone_is_a_usage_error(workspace_dir, capsys):
    scope = ["--project", "netlens", "--workspace", str(workspace_dir)]
    assert main(["milestone", "closeout", "m9", *scope]) == 2
    assert "milestone" in capsys.readouterr().err


def test_evidence_inputs_come_together(approved, capsys):
    workspace, _ = approved
    out = closeout_text(capsys, workspace, "--repo", workspace, status=2)
    assert not out.out and "--prs" in out.err


def test_workspace_errors_exit_1_with_the_comparison(approved, capsys):
    workspace, _ = approved
    (workspace / "tasks/netlens/0099-bad.md").write_text("no frontmatter\n")
    assert record(closeout(capsys, workspace, status=1), M3)["approval"]


def test_private_and_hostile_text_is_cleaned(approved, capsys):
    workspace, _ = approved
    edit(workspace, MILESTONE, OUTCOME, '"See /home/alice/plan and \\e[31mred"')
    out = closeout_text(capsys, workspace).out
    assert "alice" not in out and "\x1b" not in out
    assert "alice" not in str(closeout(capsys, workspace))


@pytest.mark.parametrize(
    ("limit", "reason"), [("MAX_READS", "limit"), ("MAX_VERSIONS", "not be read")]
)
def test_history_over_a_limit_is_not_compared(approved, capsys, monkeypatch, limit, reason):
    monkeypatch.setattr(closeout_commits, limit, 1)
    _assert_not_compared(closeout(capsys, approved[0]), reason)


def test_checklists_without_ids_line_up_around_an_inserted_item():
    assert closeout_module._paired(("a", "b"), ("new", "a", "b")) == [
        (None, "new"),
        ("a", "a"),
        ("b", "b"),
    ]


def test_long_lists_are_cut_and_counted(approved, capsys, monkeypatch):
    monkeypatch.setattr(closeout_module, "MAX_RECORDS", 1)
    monkeypatch.setattr(closeout_module, "MAX_ITEMS", 1)
    data = closeout(capsys, approved[0])
    assert data["omitted"] == {"acceptance_items": 1, "tasks": 1}
    assert "not shown  1 acceptance items, 1 tasks" in closeout_text(capsys, approved[0]).out


def test_a_hidden_difference_is_said_to_be_hidden(approved, capsys):
    workspace, _ = approved
    edit(workspace, FEATURE, "Graph updates at least once per second.", '"See /srv/one"')
    edit(workspace, DECISION, "decided_on: 2026-11-21", "decided_on: 2026-12-02")
    commit(workspace, "docs: approve again")
    edit(workspace, FEATURE, "/srv/one", "/srv/two")
    assert "the difference is not shown" in closeout_text(capsys, workspace).out
