"""Reading the history stops at a limit, and evidence covers every feature that is listed."""

from hashlib import sha256

import pytest

from closeout_support import (
    DECISION,
    FEATURE,
    IN_M3,
    add_pair,
    approved_history,
    closeout,
    commit,
    edit,
    evidence,
    git,
    history_calls,
    line,
    record,
    snapshot,
)
from etat_major import closeout_git
from etat_major.closeout_history import load_history
from etat_major.workspace import load_workspace
from junit_support import case, suite, write

M3, F31, F32 = "milestone:netlens/m3", "feature:netlens/0031", "feature:netlens/0032"
FAILED, SKIPPED = "<failure/>", "<skipped/>"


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


@pytest.mark.parametrize("budget", [1, 1200])
def test_the_size_limit_of_the_progress_report_cuts_no_proof(
    workspace_dir, tmp_path, capsys, monkeypatch, budget
):
    """Tests of a feature that left must not push out the proof of a current one."""
    approved_history(workspace_dir)
    add_pair(workspace_dir, 32, milestone=True)
    commit(workspace_dir, "docs: approve a second feature")
    edit(workspace_dir, "features/netlens/0032-extra.md", IN_M3, "")
    head = commit(workspace_dir, "docs: move it out")
    cases = [case(f"{ref[-4:]}-{n}", f"{ref}#a1") for ref in (F31, F32) for n in range(21)]
    report = write(tmp_path / "junit.xml", suite(*cases, revision=head))
    monkeypatch.setattr("etat_major.acceptance_tests.MAX_BYTES", budget)
    data = closeout(capsys, workspace_dir, *evidence(tmp_path, workspace_dir), "--junit", report)
    for ref in (F31, F32):
        item = line(record(data, ref), "acceptance a1")
        assert item["delivery"] == "delivered"
        assert len(item["evidence"]) == 20
        assert all(name.startswith(f"test:test_scan.{ref[-4:]}-") for name in item["evidence"])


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
