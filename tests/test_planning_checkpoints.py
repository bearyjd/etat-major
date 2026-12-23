"""Planning lists milestones without checkpoints and checkpoints that no task links to."""

import json
import re
from html import unescape

import pytest

from etat_major import planning_checkpoints
from etat_major.planning_html import render
from etat_major.planning_view import PlanningInputs, load_planning_view, planning_payload

KINDS = ("commit", "pr", "check", "release", "acceptance")
ACCEPTED = "accepted_by: alice\naccepted_on: 2026-11-21\n"
HOSTILE = "<img src=x onerror=alert(1)><script>x</script> /srv/private/key"


def _milestone(root, id_, steps=(), title="Example", project="example"):
    folder = root / "milestones" / project
    folder.mkdir(parents=True, exist_ok=True)
    rows = "".join(
        f"  - {{id: {step}, title: {json.dumps(name)}, proof: {proof}}}\n"
        for step, name, proof in steps
    )
    (folder / f"{id_}-example.md").write_text(
        f"---\nid: {id_}\ntitle: {json.dumps(title)}\nhorizon: now\noutcome: One\n"
        f"{f'checkpoints:{chr(10)}{rows}' if rows else ''}---\n"
    )


def _task(root, task_id, extra="", *, status="ready", project="example"):
    folder = root / "tasks" / project
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{task_id}-task.md").write_text(
        f"---\nid: '{task_id}'\ntitle: Example\ninitiative: demo\nproject: {project}\n"
        f"owner: alice\nstatus: {status}\n{extra}---\n"
    )


def _view(root, project="example"):
    return load_planning_view(PlanningInputs(root, project))


def _section(html):
    if '<section id="checkpoint-links">' not in html:
        return ""
    return html.split('<section id="checkpoint-links">', 1)[1].split("</section>", 1)[0]


def _text(html):
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", html)).split())


def _listed(root):
    return _text(_section(render(_view(root))))


def _steps(*kinds):
    return [(f"c-{kind}", f"Step {kind}", kind) for kind in kinds]


def test_lists_milestones_without_checkpoints_and_unlinked_checkpoints(tmp_path):
    _milestone(tmp_path, "m1", title="Bare one")
    _milestone(tmp_path, "m2", _steps("pr", "commit"), title="Stepped one")
    _task(tmp_path, "0001", "milestone: m2\ncheckpoint: c-pr\n")
    text = _listed(tmp_path)
    bare, unlinked = text.split("Checkpoints no task links to")
    assert "Milestones without checkpoints" in bare
    assert "Bare one" in bare and "example/m1" in bare and "Stepped one" not in bare
    assert "Step commit" in unlinked and "example/m2" in unlinked
    assert "Step pr" not in unlinked and "Bare one" not in unlinked


def test_a_task_of_the_milestone_without_a_checkpoint_is_not_a_link(tmp_path):
    _milestone(tmp_path, "m2", _steps("pr"))
    _task(tmp_path, "0001", "milestone: m2\n")
    assert "Step pr" in _listed(tmp_path)


def test_a_link_counts_only_in_its_own_milestone_and_project(tmp_path):
    for id_ in ("m1", "m2"):
        _milestone(tmp_path, id_, _steps("pr"))
    _milestone(tmp_path, "m2", _steps("pr"), project="other", title="Elsewhere")
    _task(tmp_path, "0001", "milestone: m1\ncheckpoint: c-pr\n")
    _task(tmp_path, "0001", "milestone: m2\ncheckpoint: c-pr\n", project="other")
    text = _listed(tmp_path)
    assert "example/m2" in text and "example/m1" not in text
    assert "Elsewhere" not in text and "other/" not in text


def test_nothing_is_shown_when_every_checkpoint_has_a_link(tmp_path):
    _milestone(tmp_path, "m2", _steps("pr"))
    _task(tmp_path, "0001", "milestone: m2\ncheckpoint: c-pr\n")
    assert _section(render(_view(tmp_path))) == ""


def test_wording_claims_neither_failure_nor_proof(tmp_path):
    _milestone(tmp_path, "m1")
    _milestone(tmp_path, "m2", _steps(*KINDS))
    text = _listed(tmp_path)
    assert "does not mean the work is missing or failed" in text
    assert "A link is not proof" in text and "never stored" in text
    assert "%" not in text and "data-state" not in _section(render(_view(tmp_path)))
    for claim in ("proven", "complete", "score", "unproven", "overdue"):
        assert claim not in text.lower()


@pytest.mark.parametrize(
    ("kind", "wording"),
    [
        ("commit", "a linked task's commit on the default branch"),
        ("pr", "a linked task's merged pull request"),
        ("check", "passing recorded checks on a linked task's merged pull request"),
        ("release", "a release tag that contains a linked task's merged pull request"),
        ("acceptance", "a person's acceptance recorded on a linked task that is done"),
    ],
)
def test_each_proof_kind_says_what_would_be_recorded(tmp_path, kind, wording):
    _milestone(tmp_path, "m2", _steps(kind))
    assert f"Needs {wording}" in _listed(tmp_path)


def test_acceptance_wording_matches_how_the_code_proves_it(tmp_path):
    def state():
        [row] = _view(tmp_path).roadmap.milestones[0].checkpoints
        return row.state

    _milestone(tmp_path, "m2", _steps("acceptance"))
    _task(tmp_path, "0001", f"milestone: m2\n{ACCEPTED}", status="done")
    assert state() == "unverified"  # acceptance on a task that does not link proves nothing
    assert "Step acceptance" in _listed(tmp_path)
    _task(tmp_path, "0001", "milestone: m2\ncheckpoint: c-acceptance\n")
    assert state() == "unverified"  # linked, so no longer listed, and still not proven
    assert _listed(tmp_path) == ""
    _task(tmp_path, "0001", f"milestone: m2\ncheckpoint: c-acceptance\n{ACCEPTED}", status="done")
    assert state() == "proven"


def test_record_problems_are_named_because_a_link_may_be_missing(tmp_path):
    _milestone(tmp_path, "m2", _steps("pr"))
    assert "a link may be missing" not in _listed(tmp_path)
    (tmp_path / "tasks" / "example").mkdir(parents=True)
    (tmp_path / "tasks" / "example" / "0001-bad.md").write_text("---\nid: [oops\n---\n")
    assert "a link may be missing" in _listed(tmp_path)


def test_hostile_titles_are_escaped_and_redacted(tmp_path):
    _milestone(tmp_path, "m1", title=HOSTILE)
    _milestone(tmp_path, "m2", [("c1", HOSTILE, "pr")], title=HOSTILE)
    section = _section(render(_view(tmp_path)))
    assert section.count("&lt;img src=x") == 3
    assert "<img" not in section and "<script" not in section and "/srv/private" not in section


def test_long_lists_are_cut_with_a_count(tmp_path, monkeypatch):
    monkeypatch.setattr(planning_checkpoints, "MAX_ROWS", 2)
    for n in range(1, 4):
        _milestone(tmp_path, f"m{n}")
    _milestone(tmp_path, "m9", _steps(*KINDS))
    text = _listed(tmp_path)
    assert "1 more milestone not shown" in text and "3 more checkpoints not shown" in text
    assert "example/m3" not in text


def test_the_export_and_the_workspace_are_unchanged(tmp_path):
    _milestone(tmp_path, "m1")
    _milestone(tmp_path, "m2", _steps("pr"))
    before = {path: path.read_bytes() for path in tmp_path.rglob("*.md")}
    view = _view(tmp_path)
    render(view)
    payload = planning_payload(view)
    assert set(payload) == {
        *("schema", "project", "features", "components", "tasks", "sources", "issues"),
        *("version", "roadmap"),
    }
    assert set(payload["roadmap"]["milestones"][1]["checkpoints"][0]) == {
        *("id", "title", "proof", "state", "proofs"),
    }
    assert {path: path.read_bytes() for path in tmp_path.rglob("*.md")} == before


def test_a_finished_milestone_says_that_closeout_is_not_recorded_and_optional(tmp_path):
    _milestone(tmp_path, "m1", _steps("acceptance"))
    _task(tmp_path, "0001", f"milestone: m1\ncheckpoint: c-acceptance\n{ACCEPTED}", status="done")
    _milestone(tmp_path, "m2", _steps("pr"), title="Open one")
    text = _text(render(_view(tmp_path)))
    assert text.count("Closeout is not recorded") == 1
    assert "Skipping it is allowed and blocks nothing" in text.split("Open one")[0]
