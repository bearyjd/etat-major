"""The closeout patch changes wording only, and a person applies it."""

import json

import pytest

from closeout_support import (
    DECISION,
    FEATURE,
    MILESTONE,
    TASK,
    approved_history,
    closeout,
    closeout_text,
    commit,
    edit,
    line,
    record,
    snapshot,
)
from etat_major.cli import main
from patch_support import apply_patch

M3, F31, T42 = "milestone:netlens/m3", "feature:netlens/0031", "task:netlens/0042"


@pytest.fixture
def workspace(workspace_dir):
    approved_history(workspace_dir)
    return workspace_dir


def _proposal(capsys, workspace, kind):
    """Return the starting proposal the comparison offers for one record."""
    rows = closeout(capsys, workspace)["proposals"]
    return next(row for row in rows if row.get("kind", "milestone") == kind)


def _save(tmp_path, proposal, name="wording.json"):
    path = tmp_path / name
    path.write_text(json.dumps(proposal), encoding="utf-8")
    return path


def test_an_edited_proposal_becomes_a_patch_that_applies(workspace, tmp_path, capsys):
    milestone = _proposal(capsys, workspace, "milestone")
    milestone["set"]["outcome"] = "Users can see the last round-trip time"
    milestone["set"]["checkpoints"][0]["title"] = "Number on screen"
    feature = _proposal(capsys, workspace, "feature")
    feature["set"]["acceptance"][0]["text"] = "Number updates every five seconds."
    files = (_save(tmp_path, milestone, "m.json"), _save(tmp_path, feature, "f.json"))
    before = snapshot(workspace)
    result = closeout_text(capsys, workspace, "--wording", files[0], "--wording", files[1])
    assert snapshot(workspace) == before
    changed = [
        row[1:].strip()
        for row in result.out.splitlines()
        if row.startswith("+") and not row.startswith("+++")
    ]
    assert sorted(changed) == [
        "outcome: Users can see the last round-trip time",
        "text: Number updates every five seconds.",
        "title: Number on screen",
    ]
    apply_patch(workspace, result.out)
    commit(workspace, "docs: close out the wording")
    data = closeout(capsys, workspace)
    assert line(record(data, M3), "outcome")["now"] == "Users can see the last round-trip time"
    assert line(record(data, F31), "acceptance a1")["wording"] == "changed"
    assert main(["workspace", "validate", "--workspace", str(workspace)]) == 0


@pytest.mark.parametrize(
    ("kind", "changes"),
    [
        ("task", {"status": "done"}),
        ("task", {"status": "blocked"}),
        ("task", {"depends_on": []}),
        ("task", {"accepted_by": "someone"}),
        ("task", {"acceptance": []}),
        ("feature", {"accepted_by": "someone", "accepted_on": "2026-12-02"}),
        ("feature", {"acceptance": [{"id": "a1", "text": "Only one item left."}]}),
        ("feature", {"decisions": ["decision:0013"]}),
        ("milestone", {"horizon": "later"}),
        ("milestone", {"target_date": None}),
        ("milestone", {"checkpoints": []}),
        ("milestone", {"checkpoints": [{"id": "graph", "title": "Same", "proof": "commit"}]}),
    ],
)
def test_anything_but_wording_is_refused(workspace, tmp_path, capsys, kind, changes):
    proposal = _proposal(capsys, workspace, kind)
    proposal["set"] = changes
    result = closeout_text(capsys, workspace, "--wording", _save(tmp_path, proposal), status=2)
    assert not result.out and "set." in result.err


@pytest.mark.parametrize(
    ("items", "moved"),
    [
        (["Second item", "First item", "Third item"], True),
        (["Second item", "Third item", "New item"], True),  # one dropped, one added
        (["New item", "First  item ", "Third item"], True),  # spacing does not hide a move
        (["First item", "Second item, reworded", "Third item"], False),
        (["One", "Two", "Three"], False),
    ],
)
def test_a_task_item_cannot_move(workspace, tmp_path, capsys, items, moved):
    old = "acceptance:\n  - Graph updates at least once per second\n"
    edit(workspace, TASK, old, "acceptance:\n  - First item\n  - Second item\n  - Third item\n")
    proposal = _proposal(capsys, workspace, "task")
    proposal["set"]["acceptance"] = items
    path = _save(tmp_path, proposal)
    result = closeout_text(capsys, workspace, "--wording", path, status=2 if moved else 0)
    assert bool(result.out) is not moved
    assert ("set.acceptance" in result.err and "in order" in result.err) is moved


@pytest.mark.parametrize("schema", ["etat-major/decision-proposal@1", "etat-major/other@1", 3])
def test_decisions_and_reviews_cannot_be_proposed(workspace, tmp_path, capsys, schema):
    path = _save(tmp_path, {"schema": schema, "question": "Is it done?"})
    result = closeout_text(capsys, workspace, "--wording", path, status=2)
    assert not result.out and "schema" in result.err


def test_an_accepted_record_offers_no_proposal_and_is_refused(workspace, tmp_path, capsys):
    proposal = _proposal(capsys, workspace, "feature")
    rows = closeout(capsys, workspace)["proposals"]
    assert not any(row.get("record") == "0041" for row in rows)  # done and accepted
    accepted = "accepted_by: maintainer\naccepted_on: 2026-12-02\narchitecture:\n"
    edit(workspace, FEATURE, "architecture:\n", accepted)
    assert all(row.get("kind") != "feature" for row in closeout(capsys, workspace)["proposals"])
    proposal["set"]["acceptance"][0]["text"] = "New text."
    path = _save(tmp_path, proposal)
    assert not closeout_text(capsys, workspace, "--wording", path, status=1).out  # now stale
    row = record(closeout(capsys, workspace), F31)
    path = _save(tmp_path, proposal | {"base": row["revision"]})
    refused = closeout_text(capsys, workspace, "--wording", path, status=2)
    assert not refused.out and "human acceptance" in refused.err


def test_a_stale_or_repeated_or_outside_record_is_refused(workspace, tmp_path, capsys):
    task = _proposal(capsys, workspace, "task")
    task["set"]["acceptance"] = ["Graph updates daily"]
    path = _save(tmp_path, task)
    assert closeout_text(capsys, workspace, "--wording", path).out
    repeated = closeout_text(capsys, workspace, "--wording", path, "--wording", path, status=2)
    assert not repeated.out
    edit(workspace, TASK, "title: Show recent", "title: Show the recent")
    stale = closeout_text(capsys, workspace, "--wording", path, status=1)
    assert not stale.out and "stale" in stale.err
    edit(workspace, TASK, "milestone: m3\ncheckpoint: graph\n", "")
    outside = closeout_text(capsys, workspace, "--wording", path, status=2)
    assert not outside.out and "milestone" in outside.err


def test_another_milestone_is_refused(workspace, tmp_path, capsys):
    text = (workspace / MILESTONE).read_text().replace("id: m3", "id: m4")
    (workspace / "milestones/netlens/m4-next.md").write_text(text)
    proposal = _proposal(capsys, workspace, "milestone")
    proposal |= {"milestone": "m4", "set": {"outcome": "Other"}}
    result = closeout_text(capsys, workspace, "--wording", _save(tmp_path, proposal), status=2)
    assert not result.out and "milestone" in result.err


def test_an_unedited_proposal_changes_nothing_and_is_refused(workspace, tmp_path, capsys):
    path = _save(tmp_path, _proposal(capsys, workspace, "milestone"))
    assert "does not change" in closeout_text(capsys, workspace, "--wording", path, status=2).err


def test_the_patch_is_text_only(workspace, tmp_path, capsys):
    path = _save(tmp_path, _proposal(capsys, workspace, "milestone"))
    args = ["milestone", "closeout", "m3", "--project", "netlens", "--workspace", str(workspace)]
    assert main([*args, "--wording", str(path), "--format", "json"]) == 2
    assert json.loads(capsys.readouterr().out)["data"] is None


def test_no_decision_file_is_ever_in_the_patch(workspace, tmp_path, capsys):
    proposal = _proposal(capsys, workspace, "milestone")
    proposal["set"] = {"outcome": "status: approved"}
    out = closeout_text(capsys, workspace, "--wording", _save(tmp_path, proposal)).out
    assert DECISION not in out and "+outcome: 'status: approved'" in out
