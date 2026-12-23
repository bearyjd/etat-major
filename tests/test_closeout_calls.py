"""The number of Git calls does not depend on records that the milestone does not use."""

import shutil

import pytest

from closeout_support import (
    DECISION,
    MILESTONE,
    add_pair,
    approved_history,
    commit,
    edit,
    git,
    history_calls,
    link,
)
from etat_major import closeout_commits, closeout_git
from etat_major.closeout_history import load_history
from etat_major.workspace import load_workspace


def test_unrelated_features_and_decisions_cost_no_git_calls(workspace_dir, git_calls):
    approved_history(workspace_dir)
    add_pair(workspace_dir, 100)  # with two approvals, their order costs one more call
    commit(workspace_dir, "docs: approve one")
    before, first = history_calls(workspace_dir, git_calls)
    for number in range(101, 113):
        add_pair(workspace_dir, number)
        commit(workspace_dir, f"docs: approve {number}")
    after, history = history_calls(workspace_dir, git_calls)
    assert after == before
    assert history.plan == first.plan and history.plan
    assert history.features == first.features
    assert set(history.features) | set(history.reasons) == {"0031"}


def test_unrelated_features_of_one_decision_cost_no_git_calls(workspace_dir, git_calls):
    link(workspace_dir)
    refs = ", ".join(f"feature:netlens/{number:04}" for number in range(100, 112))
    for number in range(100, 112):
        add_pair(workspace_dir, number)
        (workspace_dir / f"decisions/{number + 1000}-extra.md").unlink()
        edit(
            workspace_dir,
            f"features/netlens/0{number}-extra.md",
            f"decision:{number + 1000}",
            "decision:0012",
        )
    git(workspace_dir, "init", "-q", "-b", "main")
    commit(workspace_dir, "docs: approve one")
    before, _ = history_calls(workspace_dir, git_calls)
    edit(workspace_dir, DECISION, "[feature:netlens/0031]", f"[feature:netlens/0031, {refs}]")
    edit(workspace_dir, DECISION, "decided_on: 2026-11-21", "decided_on: 2026-12-02")
    commit(workspace_dir, "docs: approve all")
    after, history = history_calls(workspace_dir, git_calls)
    assert after <= before + 1  # two approvals now need their order
    assert set(history.features) == {"0031"}


def approve_before_the_milestone_file(workspace, count: int, *, named: bool) -> str:
    """Approve unrelated pairs, then add the milestone and approve its feature."""
    link(workspace)
    edit(workspace, DECISION, "status: approved", "status: proposed")
    milestone = (workspace / MILESTONE).read_text()
    (workspace / MILESTONE).unlink()
    old = workspace / "features/netlens/0099-old.md"
    if not named:
        old.write_text("---\nid: old schema\n---\n")
    git(workspace, "init", "-q", "-b", "main")
    commit(workspace, "docs: propose")
    for number in range(100, 100 + count):
        add_pair(workspace, number, milestone=named)
        name = f"decisions/{number + 1000}-extra.md"
        edit(workspace, name, "status: proposed", "status: approved")
        commit(workspace, f"docs: approve {number}")
    old.unlink(missing_ok=True)
    (workspace / MILESTONE).write_text(milestone)
    commit(workspace, "docs: add the milestone")
    edit(workspace, DECISION, "status: proposed", "status: approved")
    return commit(workspace, "docs: approve the plan")


@pytest.mark.parametrize("named", [True, False], ids=["named early", "unreadable feature"])
def test_approvals_before_the_milestone_file_cost_no_git_calls(
    workspace_dir, tmp_path, git_calls, named
):
    """Each of these commits may hold the plan, so each is asked for the milestone file."""
    counts = set()
    for count in (2, 12):
        workspace = shutil.copytree(workspace_dir, tmp_path / f"copy{count}")
        oid = approve_before_the_milestone_file(workspace, count, named=named)
        calls, history = history_calls(workspace, git_calls)
        assert history.plan and history.plan.approval.commit == oid
        counts.add(calls)
    assert len(counts) == 1


def test_parallel_approvals_of_the_plan_cost_no_git_calls_each(workspace_dir, git_calls):
    link(workspace_dir)
    git(workspace_dir, "init", "-q", "-b", "main")
    edit(workspace_dir, DECISION, "status: approved", "status: proposed")
    base = commit(workspace_dir, "docs: propose")
    counts = []
    for numbers in (range(100, 102), range(102, 108)):
        for number in numbers:
            git(workspace_dir, "checkout", "-q", "-b", f"b{number}", base)
            add_pair(workspace_dir, number, milestone=True)
            name = f"decisions/{number + 1000}-extra.md"
            edit(workspace_dir, name, "status: proposed", "status: approved")
            commit(workspace_dir, f"docs: approve {number}")
            git(workspace_dir, "checkout", "-q", "main")
            git(workspace_dir, "merge", "-q", "--no-ff", "-m", "merge", f"b{number}")
        calls, history = history_calls(workspace_dir, git_calls)
        assert history.plan is None and "parallel" in history.reason
        counts.append(calls)
    assert counts[0] == counts[1]


@pytest.mark.parametrize("shape", ["one long branch", "branches from one commit"])
def test_clean_merges_do_not_count_as_changes_of_a_decision(
    workspace_dir, monkeypatch, git_calls, shape
):
    """Each merge of a branch without a Decision differs from that parent, but changes nothing."""
    first = approved_history(workspace_dir)
    base = git(workspace_dir, "rev-parse", "HEAD")
    git(workspace_dir, "branch", "side")
    monkeypatch.setattr(closeout_commits, "MAX_VERSIONS", 3)
    counts = []
    for numbers in (range(100, 102), range(102, 110)):
        for number in numbers:
            git(workspace_dir, "checkout", "-q", "side")
            if shape != "one long branch":
                git(workspace_dir, "reset", "-q", "--hard", base)
            add_pair(workspace_dir, number + 100)
            commit(workspace_dir, f"docs: approve {number + 100}")
            git(workspace_dir, "checkout", "-q", "main")
            add_pair(workspace_dir, number)
            commit(workspace_dir, f"docs: approve {number}")
            git(workspace_dir, "merge", "-q", "--no-ff", "-m", "merge", "side")
        calls, history = history_calls(workspace_dir, git_calls)
        assert history.plan and history.plan.approval.commit == first
        assert history.features["0031"].approval.commit == first
        counts.append(calls)
    assert counts[0] == counts[1]


def test_the_listing_grows_with_changes_and_not_with_approval_order(workspace_dir, monkeypatch):
    """Decision IDs in no useful order, and later approvals of the same Decisions."""
    first = approved_history(workspace_dir)
    numbers = [100 + index * 7 % 24 for index in range(24)]
    for number in numbers:
        add_pair(workspace_dir, number)
        commit(workspace_dir, f"docs: approve {number}")
    for number in numbers:
        name = f"decisions/{number + 1000}-extra.md"
        edit(workspace_dir, name, "decided_on: 2026-11-21", "decided_on: 2026-12-02")
        commit(workspace_dir, f"docs: approve {number} again")
    sizes = {}
    run = closeout_git._git_result

    def measured(fd, args, limit, **options):
        output, status = run(fd, args, limit, **options)
        if args[0] == "diff-tree":
            sizes[args[-1]] = output.count(b".md\0")
        return output, status

    monkeypatch.setattr(closeout_git, "_git_result", measured)
    history = load_history(workspace_dir, load_workspace(workspace_dir), "netlens", "m3")
    assert history.plan and history.plan.approval.commit == first
    # Each feature file is added once and never changed, whatever approval comes next.
    assert sizes[":(literal)features/netlens/"] == 1 + len(numbers)
