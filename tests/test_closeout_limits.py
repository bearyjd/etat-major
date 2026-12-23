"""Git calls and time stay bounded, and evidence covers every feature the comparison lists."""

import subprocess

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
    evidence,
    git,
    line,
    link,
    record,
    snapshot,
)
from etat_major import closeout_git, renames
from etat_major.closeout_history import load_history
from etat_major.workspace import load_workspace
from junit_support import case, suite, write

M3, F31, F32 = "milestone:netlens/m3", "feature:netlens/0031", "feature:netlens/0032"
IN_M3 = "milestones: [milestone:netlens/m3]\n"
FAILED, SKIPPED = "<failure/>", "<skipped/>"


def add_pair(workspace, number: int, *, milestone: bool = False) -> None:
    """Add a feature with an approved Decision of its own, outside the milestone by default."""
    feature, decision = f"{number:04}", f"{number + 1000:04}"
    text = (workspace / FEATURE).read_text().replace("0031", feature).replace("0012", decision)
    text = (
        text if milestone else text.replace(IN_M3, "").replace("tasks: [task:netlens/0042]\n", "")
    )
    (workspace / f"features/netlens/{feature}-extra.md").write_text(text)
    text = (workspace / DECISION).read_text().replace("0012", decision).replace("0031", feature)
    (workspace / f"decisions/{decision}-extra.md").write_text(text)


@pytest.fixture
def git_calls(monkeypatch):
    """Record the Git command of every subprocess the product code starts."""
    calls = []

    class Recorded(subprocess.Popen):
        def __init__(self, command, **options):
            calls.append(command)
            super().__init__(command, **options)

    monkeypatch.setattr(renames.subprocess, "Popen", Recorded)
    return calls


def history_calls(workspace, git_calls):
    ws = load_workspace(workspace)
    git_calls.clear()
    history = load_history(workspace, ws, "netlens", "m3")
    return len(git_calls), history


# Acceptance tests count for every listed feature, not only for those in the milestone now.


@pytest.mark.parametrize(
    ("result", "stale", "expected"),
    [
        ("", False, "delivered"),
        ("", True, "unverified"),
        (FAILED, False, "unverified"),
        (SKIPPED, False, "unverified"),
    ],
)
@pytest.mark.parametrize("scope", ["dropped", "left"])
def test_an_item_of_a_feature_that_left_can_read_delivered(
    workspace_dir, tmp_path, capsys, scope, result, stale, expected
):
    approved_history(workspace_dir)
    ref, name = F31, FEATURE
    if scope == "left":  # approved in the milestone, but only after the approved plan
        add_pair(workspace_dir, 32, milestone=True)
        commit(workspace_dir, "docs: approve a second feature")
        ref, name = F32, "features/netlens/0032-extra.md"
    edit(workspace_dir, name, IN_M3, "")
    head = commit(workspace_dir, "docs: move it out")
    revision = "a" * 40 if stale else head
    test = case("graph", f"{ref}#a1", result=result, revision=revision)
    report = write(tmp_path / "junit.xml", suite(test))
    data = closeout(capsys, workspace_dir, *evidence(tmp_path, workspace_dir), "--junit", report)
    row = record(data, ref)
    assert row["scope"] == scope
    item = line(row, "acceptance a1")
    assert (item["delivery"], bool(item["evidence"])) == (expected, expected == "delivered")
    assert line(row, "acceptance a2")["delivery"] == "unverified"
    assert row["delivery"] == "unverified"


# The number of Git calls does not depend on records that have nothing to do with the milestone.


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


# A limit is a stated reason, and nothing is compared.


def assert_nothing_compared(data, reason):
    for row in data["records"]:
        assert row["approval"] is None and reason in row["reason"]
        assert {item["wording"] for item in row["lines"]} == {"no-approved-version"}


def test_the_time_limit_covers_all_calls_together(workspace_dir, capsys, monkeypatch, git_calls):
    """Each call is fast enough alone, but not all of them together."""
    approved_history(workspace_dir)
    git_calls.clear()
    monkeypatch.setattr(closeout_git, "monotonic", lambda: len(git_calls) * 10.0)
    assert_nothing_compared(closeout(capsys, workspace_dir), "more time than the limit")
    assert len(git_calls) <= closeout_git.MAX_SECONDS / 10 + 1


def test_a_slow_call_gets_only_the_time_left(workspace_dir, capsys, monkeypatch):
    approved_history(workspace_dir)
    given = []
    run = closeout_git._git_result

    def slow(fd, args, limit, **options):
        given.append(options["timeout"])
        return run(fd, args, limit, **options | {"timeout": 0.0 if len(given) > 2 else 60})

    monkeypatch.setattr(closeout_git, "_git_result", slow)
    times = iter([0.0, 1.0, 5.0, 20.0])
    monkeypatch.setattr(closeout_git, "monotonic", lambda: next(times, 1e6))
    assert_nothing_compared(closeout(capsys, workspace_dir), "more time than the limit")
    assert given == [closeout_git.MAX_SECONDS - used for used in (1.0, 5.0, 20.0)]


def test_the_records_read_together_are_bounded(workspace_dir, capsys, monkeypatch):
    approved_history(workspace_dir)
    monkeypatch.setattr(closeout_git, "MAX_BYTES", 100)
    assert_nothing_compared(closeout(capsys, workspace_dir), "limit")


# What a batch cannot read counts against that record only.


@pytest.mark.parametrize("damage", ["missing", "oversized"])
def test_one_unreadable_unrelated_version_does_not_stop_the_batch(workspace_dir, capsys, damage):
    oid = approved_history(workspace_dir)
    add_pair(workspace_dir, 100)
    extra = workspace_dir / "decisions/1100-extra.md"
    if damage == "oversized":
        extra.write_text(extra.read_text() + "x" * (1024 * 1024))
    commit(workspace_dir, "docs: approve another")
    if damage == "missing":
        blob = git(workspace_dir, "rev-parse", "HEAD:decisions/1100-extra.md")
        (workspace_dir / ".git/objects" / blob[:2] / blob[2:]).unlink()
    status = 1 if damage == "oversized" else 0
    data = closeout(capsys, workspace_dir, status=status)
    assert record(data, M3)["approval"]["commit"] == oid
    assert record(data, F31)["approval"]["commit"] == oid


def test_records_are_read_in_bounded_batches(workspace_dir, monkeypatch, git_calls):
    approved_history(workspace_dir)
    _, whole = history_calls(workspace_dir, git_calls)
    monkeypatch.setattr(closeout_git, "MAX_BATCH", 1)
    _, split = history_calls(workspace_dir, git_calls)
    assert split == whole and split.plan


# Merges. A decision that a merge itself changed is read with Git's own simplified history.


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


def test_batched_reads_run_no_configured_program_and_write_nothing(workspace_dir, tmp_path):
    approved_history(workspace_dir)
    marker = tmp_path / "ran"
    program = tmp_path / "program"
    program.write_text(f"#!/bin/sh\ntouch {marker}\ncat\n")
    program.chmod(0o755)
    (workspace_dir / ".git/info/attributes").write_text("* diff=evil filter=evil\n")
    names = ("diff.external", "diff.evil.command", "diff.evil.textconv", "core.fsmonitor")
    for name in (*names, "filter.evil.smudge", "filter.evil.clean", "core.pager"):
        git(workspace_dir, "config", name, str(program))
    before = snapshot(workspace_dir)
    assert load_history(workspace_dir, load_workspace(workspace_dir), "netlens", "m3").plan
    assert not marker.exists()
    assert snapshot(workspace_dir) == before
