"""Checkpoint proofs are derived from a linked task's recorded evidence, never stored."""

import json
from pathlib import Path

import pytest

from etat_major.cli import main
from etat_major.evidence import load_progress
from etat_major.planning_html import render
from etat_major.planning_roadmap import build_roadmap
from etat_major.planning_view import PlanningInputs, load_planning_view
from etat_major.record_proposal import record_revision
from etat_major.taskfile import parse_task
from etat_major.workspace import load_workspace
from test_planning_schema import _errors
from test_progress import History

DEMO = Path(__file__).parent / "fixtures" / "demo-workspace"
KINDS = ("commit", "pr", "check", "release", "acceptance")


@pytest.fixture
def history(tmp_path):
    h = History(tmp_path)
    steps = "".join(f"  - {{id: c-{k}, title: Step {k}, proof: {k}}}\n" for k in KINDS)
    h.record(
        "milestones/netlens/m3-latency.md",
        f"id: m3\ntitle: Latency\nhorizon: now\noutcome: One graph\ncheckpoints:\n{steps}",
    )
    return h


def link(history, kind, extra="", **kwargs):
    history.task(f"milestone: m3\ncheckpoint: c-{kind}\n{extra}", **kwargs)


def progress(history):
    return load_progress(
        history.workspace, history.repo, history.prs, history.releases, use_clock=False
    )


def roadmap(history):
    return build_roadmap(load_workspace(history.workspace), "netlens", progress(history))


def states(history):
    rows = roadmap(history).milestones[0].checkpoints
    return {r.id: (r.state, r.proofs) for r in rows}


def merged(history):
    merge = history.commit("Merge latency")
    history.set_prs(history.pr(mergeCommit={"oid": merge}))
    return merge


def test_unlinked_checkpoints_are_unverified(history):
    history.task("milestone: m3")
    assert all(v == ("unverified", ()) for v in states(history).values())


def test_open_draft_pr_does_not_prove_a_pr_checkpoint(history):
    link(history, "pr")
    history.set_prs(history.pr(state="OPEN", isDraft=True, mergedAt=None, mergeCommit=None))
    assert states(history)["c-pr"] == ("unverified", ())


def test_merged_pr_proves_a_pr_checkpoint(history):
    link(history, "pr")
    merged(history)
    assert states(history)["c-pr"] == ("proven", ("pr:7",))
    assert states(history)["c-check"] == ("unverified", ())


def test_a_link_proves_only_its_own_checkpoint(history):
    link(history, "pr")
    merged(history)
    assert [s for s, _ in states(history).values()].count("proven") == 1


def test_commit_checkpoint_needs_a_commit_on_the_default_branch(history):
    link(history, "commit")
    history.git("switch", "-c", "task/netlens-0042-latency")
    history.commit("Branch-only work")
    history.git("switch", "main")
    assert states(history)["c-commit"] == ("unverified", ())
    on_main = history.commit("Work\n\nTask: netlens/0042")
    assert states(history)["c-commit"] == ("proven", (f"commit:{on_main}",))


def test_commit_checkpoint_accepts_a_merged_pr_commit(history):
    link(history, "commit")
    merge = merged(history)
    assert states(history)["c-commit"] == ("proven", (f"commit:{merge}",))


def test_check_checkpoint_needs_a_recorded_passing_check(history):
    link(history, "check")
    merged(history)  # the fixture PR's only check failed
    assert states(history)["c-check"] == ("unverified", ())
    passing = [{"__typename": "StatusContext", "state": "SUCCESS"}]
    merge = history.commit("Merge latency")
    history.set_prs(history.pr(mergeCommit={"oid": merge}, statusCheckRollup=passing))
    assert states(history)["c-check"] == ("proven", ("pr:7/check:1",))


@pytest.mark.parametrize(
    "overrides",
    [
        {"state": "OPEN", "isDraft": True},
        {"state": "OPEN", "isDraft": False},
        {"state": "CLOSED"},
    ],
)
def test_unmerged_pr_with_a_passing_check_proves_nothing(history, overrides):
    link(history, "check")
    passing = [{"__typename": "StatusContext", "state": "SUCCESS"}]
    history.set_prs(
        history.pr(mergedAt=None, mergeCommit=None, statusCheckRollup=passing, **overrides)
    )
    assert states(history)["c-check"] == ("unverified", ())


@pytest.mark.parametrize("tag", ["v" + "a" * 200, "<b>&" * 60])
def test_long_tag_proof_fits_the_schema_limit(history, tag):
    link(history, "release")
    history.git("tag", "v0")
    merged(history)
    history.commit("Follow-up")
    history.git("tag", "-a", tag, "-m", "Release")
    history.write(history.releases, [{"tagName": tag, "publishedAt": "2026-01-04T00:00:00Z"}])
    (proof,) = states(history)["c-release"][1]
    assert len(proof) <= 128


def test_release_checkpoint_needs_a_tag_containing_the_merge(history):
    link(history, "release")
    history.git("tag", "v0")
    merged(history)
    assert states(history)["c-release"] == ("unverified", ())
    history.commit("Follow-up")
    history.git("tag", "-a", "v1", "-m", "Release")
    assert states(history)["c-release"] == ("proven", ("tag:v1",))


def test_acceptance_checkpoint_needs_human_acceptance(history):
    link(history, "acceptance")
    assert states(history)["c-acceptance"] == ("unverified", ())
    link(history, "acceptance", "evidence: []", status="ready")  # status alone proves nothing
    assert states(history)["c-acceptance"] == ("unverified", ())
    link(history, "acceptance", "accepted_by: reviewer\naccepted_on: 2026-01-03", status="done")
    assert states(history)["c-acceptance"] == ("proven", ("task:netlens/0042",))


def test_proofs_merge_across_tasks_and_are_capped(history):
    for n in range(41, 63):
        history.task("milestone: m3\ncheckpoint: c-pr", task_id=f"00{n}")
    prs = [
        history.pr(number=n, body=f"Task: netlens/00{n + 34}", mergeCommit=None)
        for n in range(7, 29)
    ]
    history.set_prs(*prs)
    result = roadmap(history)
    row = result.milestones[0].checkpoints[1]
    assert row.state == "proven"
    assert len(row.proofs) == 20
    assert result.omitted["references"] >= 2
    assert result.complete is False


def test_dangling_checkpoint_link_is_a_workspace_issue(history):
    history.task("checkpoint: c-pr")
    ws = load_workspace(history.workspace)
    assert [(i.field, i.blocking) for i in ws.issues] == [("checkpoint", True)]
    history.task("milestone: m3\ncheckpoint: nope")
    assert [i.field for i in load_workspace(history.workspace).issues] == ["checkpoint"]
    assert roadmap(history).complete is False


def test_valid_links_keep_the_roadmap_complete(history):
    link(history, "pr")
    assert roadmap(history).complete is True


def test_checkpoint_id_must_be_well_formed(history):
    history.task("milestone: m3\ncheckpoint: Bad Id")
    assert load_workspace(history.workspace).issues


def test_export_with_proofs_matches_the_schema(history, capsys):
    link(history, "pr")
    merged(history)
    argv = ["export", "planning", "--json", "--workspace", str(history.workspace)]
    argv += ["--project", "netlens", "--repo", str(history.repo), "--prs", str(history.prs)]
    argv += ["--releases", str(history.releases)]
    assert main(argv) == 0
    payload = json.loads(capsys.readouterr().out)
    assert _errors(payload) == []
    rows = {c["id"]: c for c in payload["roadmap"]["milestones"][0]["checkpoints"]}
    assert rows["c-pr"]["state"] == "proven"
    assert rows["c-pr"]["proofs"] == ["pr:7"]
    assert rows["c-commit"] == {**rows["c-commit"], "state": "unverified", "proofs": []}
    assert "%" not in json.dumps(payload["roadmap"])


def test_hostile_tag_names_are_sanitized(history):
    link(history, "release")
    history.git("tag", "v0")
    merged(history)
    history.commit("Follow-up")
    history.git("tag", "-a", "v1<script>", "-m", "Release")
    history.write(
        history.releases, [{"tagName": "v1<script>", "publishedAt": "2026-01-04T00:00:00Z"}]
    )
    (proof,) = states(history)["c-release"][1]
    assert proof == "tag:v1<script>"
    inputs = PlanningInputs(
        history.workspace, "netlens", repo=history.repo, prs=history.prs, releases=history.releases
    )
    page = render(load_planning_view(inputs))
    assert "<script>" not in page
    assert "tag:v1&lt;script&gt;" in page
    assert "unverified" in page


def test_the_unlinked_task_revision_does_not_change():
    pins = {
        "0041-record-latency.md": "74aaec63b7fe8258",
        "0042-show-latency.md": "78a5ba3123962908",
    }
    for name, pin in pins.items():
        assert record_revision(parse_task(DEMO / "tasks/netlens" / name)) == pin


def test_a_linked_task_revision_covers_the_link(history):
    history.task("milestone: m3")
    before = record_revision(parse_task(next((history.workspace / "tasks/netlens").glob("0042-*"))))
    link(history, "pr")
    after = record_revision(parse_task(next((history.workspace / "tasks/netlens").glob("0042-*"))))
    assert before != after
