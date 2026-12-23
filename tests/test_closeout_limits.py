"""Git calls and time stay bounded, and evidence covers every feature the comparison lists."""

import shutil
import subprocess
from hashlib import sha256

import pytest

from closeout_support import (
    DECISION,
    FEATURE,
    MILESTONE,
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


@pytest.mark.parametrize("other", ["listings", "records"])
def test_listings_and_records_share_one_byte_limit(workspace_dir, capsys, monkeypatch, other):
    """A limit that is just enough for one kind alone is too small for both."""
    approved_history(workspace_dir)
    used = {"listings": 0, "records": 0}
    run = closeout_git._git_result

    def measured(fd, args, limit, **options):
        output, status = run(fd, args, limit, **options)
        kind = {"diff-tree": "listings", "cat-file": "records"}.get(args[0])
        if kind and args[1] != "--batch-check":
            used[kind] += len(output)
        return output, status

    monkeypatch.setattr(closeout_git, "_git_result", measured)
    assert load_history(workspace_dir, load_workspace(workspace_dir), "netlens", "m3").plan
    monkeypatch.setattr(closeout_git, "MAX_BYTES", used[other])
    assert_nothing_compared(closeout(capsys, workspace_dir), "limit")


def test_a_listing_too_large_for_one_call_is_read_in_parts(workspace_dir, monkeypatch, git_calls):
    """Branches from one old commit differ much from each other, in any order."""
    approved_history(workspace_dir)
    base = git(workspace_dir, "rev-parse", "HEAD")
    for number in range(100, 108):
        git(workspace_dir, "checkout", "-q", "-b", f"b{number}", base)
        add_pair(workspace_dir, number)
        commit(workspace_dir, f"docs: approve {number}")
        git(workspace_dir, "checkout", "-q", "main")
        git(workspace_dir, "merge", "-q", "--no-ff", "-m", "merge", f"b{number}")
    before, whole = history_calls(workspace_dir, git_calls)
    monkeypatch.setattr(closeout_git, "_MAX_OUTPUT", 4000)
    after, split = history_calls(workspace_dir, git_calls)
    assert split == whole and split.plan
    assert after > before


def test_a_listing_past_its_size_limit_is_not_called_unreadable(workspace_dir, capsys, monkeypatch):
    approved_history(workspace_dir)
    monkeypatch.setattr(closeout_git, "_MAX_OUTPUT", 200)
    assert_nothing_compared(closeout(capsys, workspace_dir), "more output")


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


def damage_blob(workspace, name: str) -> None:
    """Cut off the stored object of a file at HEAD. Its header can still be read."""
    text = workspace / name
    noise = "".join(sha256(str(n).encode()).hexdigest() for n in range(200))
    text.write_text(f"{text.read_text()}\n{noise}\n")
    commit(workspace, "docs: add a long text")
    blob = git(workspace, "rev-parse", f"HEAD:{name}")
    path = workspace / ".git/objects" / blob[:2] / blob[2:]
    data = path.read_bytes()
    path.chmod(0o644)
    path.write_bytes(data[: len(data) * 2 // 3])


def test_damaged_unrelated_versions_do_not_stop_the_batch(workspace_dir, git_calls):
    oid = approved_history(workspace_dir)
    for number in (100, 101, 102):
        add_pair(workspace_dir, number)
    commit(workspace_dir, "docs: approve others")
    before, whole = history_calls(workspace_dir, git_calls)
    names = ("decisions/1100-extra.md", "decisions/1102-extra.md")
    for name in (*names, "features/netlens/0101-extra.md"):
        damage_blob(workspace_dir, name)
    calls, history = history_calls(workspace_dir, git_calls)
    assert history.plan == whole.plan and history.plan.approval.commit == oid
    assert history.features == whole.features and not history.reasons
    assert calls <= before + 4  # one for each damaged version, and one for the order


def test_a_damaged_listed_decision_is_named_as_unreadable(workspace_dir, capsys):
    oid = approved_history(workspace_dir)
    damage_blob(workspace_dir, DECISION)
    data = closeout(capsys, workspace_dir)
    assert record(data, M3)["approval"]["commit"] == oid
    row = record(data, F31)
    assert row["approval"] is None
    assert "an earlier version of a record could not be read" in row["reason"]


def test_records_are_read_in_bounded_batches(workspace_dir, monkeypatch, git_calls):
    approved_history(workspace_dir)
    _, whole = history_calls(workspace_dir, git_calls)
    monkeypatch.setattr(closeout_git, "MAX_BATCH", 1)
    _, split = history_calls(workspace_dir, git_calls)
    assert split == whole and split.plan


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
