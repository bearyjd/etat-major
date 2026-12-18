"""`decision propose` prepares a proposed Decision from a person's own fields; it writes nothing."""

import json

import pytest

from etat_major.cli import main
from etat_major.records import load_decision
from etat_major.workspace import load_workspace
from patch_support import apply_patch

SCHEMA = "etat-major/decision-proposal@1"


def _proposal(**over):
    data = {
        "schema": SCHEMA,
        "question": "Should NetLens add a host event timeline?",
        "chosen": "Add a timeline to the host detail screen.",
        "rationale": "Firsthand reports show timeouts hidden by the latency graph.",
        "alternatives": [{"option": "Keep the graph only", "why_not": "It hides timeouts."}],
        "evidence": ["research:0007#f1"],
    }
    return {**data, **over}


def _run(ws, tmp_path, proposal):
    path = tmp_path / "decision.json"
    path.write_text(json.dumps(proposal))
    return main(["decision", "propose", str(path), "--workspace", str(ws)])


def _snapshot(root):
    return {p: p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def test_patch_creates_the_next_free_proposed_decision_and_writes_nothing(
    workspace_dir, tmp_path, capsys
):
    before = _snapshot(workspace_dir)
    assert _run(workspace_dir, tmp_path, _proposal()) == 0
    patch = capsys.readouterr().out
    assert "+++ b/decisions/0014-decision.md" in patch and "new file mode 100644" in patch
    assert "+status: proposed" in patch
    assert _snapshot(workspace_dir) == before


def test_applied_patch_is_a_valid_proposed_decision_with_no_human_fields(
    workspace_dir, tmp_path, capsys
):
    _run(workspace_dir, tmp_path, _proposal(id="0020"))
    apply_patch(workspace_dir, capsys.readouterr().out)
    decision = load_decision(workspace_dir / "decisions/0020-decision.md")
    assert decision.status == "proposed"
    assert decision.decided_by is None and decision.decided_on is None
    assert [str(r) for r in decision.evidence] == ["research:0007#f1"]
    assert decision.alternatives[0].why_not == "It hides timeouts."
    assert not load_workspace(workspace_dir, validate_all=True).issues


def test_an_existing_id_is_refused(workspace_dir, tmp_path, capsys):
    assert _run(workspace_dir, tmp_path, _proposal(id="0012")) == 2
    assert "already exists" in capsys.readouterr().err


def test_ids_come_from_the_highest_in_use_not_the_count(workspace_dir, tmp_path, capsys):
    (workspace_dir / "decisions/0099-x.md").write_text("---\nid: '0099'\n---\n")
    _run(workspace_dir, tmp_path, _proposal())
    assert "decisions/0100-decision.md" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("over", "needle"),
    [
        ({"evidence": ["research:0099#f1"]}, "evidence"),
        ({"evidence": ["research:0007#f9"]}, "evidence"),
        ({"evidence": ["feature:netlens/0031"]}, "evidence"),
        ({"evidence": []}, "evidence"),
        ({"alternatives": []}, "alternatives"),
        ({"alternatives": [{"option": "x"}]}, "alternatives"),
        ({"question": ""}, "question"),
        ({"chosen": "mail me at a@b.example"}, "chosen"),
        ({"id": "14"}, "id"),
        ({"status": "approved"}, "json"),
        ({"decided_by": "human"}, "json"),
        ({"schema": "etat-major/decision-proposal@2"}, "schema"),
    ],
)
def test_invalid_proposals_are_usage_errors(workspace_dir, tmp_path, capsys, over, needle):
    assert _run(workspace_dir, tmp_path, _proposal(**over)) == 2
    err = capsys.readouterr().err
    assert err.startswith("error:") and needle in err and str(tmp_path) not in err


def test_unreviewed_research_cannot_back_a_decision(workspace_dir, tmp_path, capsys):
    path = workspace_dir / "research/0007-android-network-tools.md"
    path.write_text(path.read_text().replace("status: reviewed", "status: unreviewed"))
    assert _run(workspace_dir, tmp_path, _proposal()) == 2
    assert "reviewed" in capsys.readouterr().err
