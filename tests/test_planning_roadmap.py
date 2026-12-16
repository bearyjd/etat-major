import json

from etat_major.cli import main
from test_planning_schema import _errors


def _export(workspace_dir, capsys):
    assert (
        main(
            [
                "export",
                "planning",
                "--json",
                "--workspace",
                str(workspace_dir),
                "--project",
                "netlens",
            ]
        )
        == 0
    )
    payload = json.loads(capsys.readouterr().out)
    assert _errors(payload) == []
    return payload


def test_planning_exports_milestone_membership_and_authored_acceptance(workspace_dir, capsys):
    feature = next((workspace_dir / "features/netlens").glob("0031-*.md"))
    feature.write_text(
        feature.read_text().replace(
            "acceptance:", "milestones: [milestone:netlens/m3]\nacceptance:"
        )
    )
    payload = _export(workspace_dir, capsys)
    roadmap = payload["roadmap"]
    assert roadmap["complete"] is True
    assert roadmap["milestones"] == [
        {
            "id": "netlens/m3",
            "title": "Latency history",
            "horizon": "now",
            "outcome": "Users can see recent round-trip times for a host",
            "target_date": "2027-03-01",
            "task_ids": ["netlens/0041", "netlens/0042"],
            "feature_ids": ["netlens/0031"],
            "checkpoints": [],
            "revision": "28792dccb53a3d68",
        }
    ]
    tasks = {row["id"]: row for row in roadmap["task_details"]}
    assert tasks["netlens/0042"]["blockers"] == []
    assert tasks["netlens/0042"]["acceptance"] == ["Graph updates at least once per second"]
    assert roadmap["feature_details"][0]["acceptance"][0]["state"] == "unverified"


def test_planning_roadmap_keeps_open_and_missing_dependencies_distinct(workspace_dir, capsys):
    tasks_dir = workspace_dir / "tasks/netlens"
    first = next(tasks_dir.glob("0041-*.md"))
    first.write_text(
        first.read_text()
        .replace("status: done", "status: blocked")
        .replace("accepted_by: maintainer\n", "")
        .replace("accepted_on: 2026-11-21\n", "")
    )
    second = next(tasks_dir.glob("0042-*.md"))
    second.write_text(second.read_text().replace("depends_on: [0041]", "depends_on: [0041, 0049]"))
    payload = _export(workspace_dir, capsys)
    roadmap = payload["roadmap"]
    assert roadmap["complete"] is False
    tasks = {row["id"]: row for row in roadmap["task_details"]}
    assert tasks["netlens/0041"]["explicitly_blocked"] is True
    assert tasks["netlens/0042"]["blockers"] == [
        {"id": "netlens/0041", "status": "open"},
        {"id": "netlens/0049", "status": "missing"},
    ]


def test_partial_roadmap_preserves_legacy_planning_on_size_limit(
    workspace_dir, capsys, monkeypatch
):
    monkeypatch.setattr("etat_major.planning_roadmap.MAX_BYTES", 128)
    payload = _export(workspace_dir, capsys)
    assert len(payload["tasks"]) == 2
    assert payload["roadmap"] == {
        "milestones": [],
        "task_details": [],
        "feature_details": [],
        "complete": False,
        "omitted": {"milestones": 1, "task_details": 2, "feature_details": 1},
    }


def test_planning_exports_checkpoints_as_unverified(workspace_dir, capsys):
    milestone = next((workspace_dir / "milestones/netlens").glob("m3-*.md"))
    milestone.write_text(
        milestone.read_text().replace(
            "outcome:",
            "checkpoints:\n"
            "  - {id: c1, title: Rows render, proof: pr}\n"
            "  - {id: c2, title: Maintainer accepts it, proof: acceptance}\n"
            "outcome:",
        )
    )
    payload = _export(workspace_dir, capsys)
    [row] = payload["roadmap"]["milestones"]
    assert row["checkpoints"] == [
        {
            "id": "c1",
            "title": "Rows render",
            "proof": "pr",
            "state": "unverified",
            "proofs": [],
        },
        {
            "id": "c2",
            "title": "Maintainer accepts it",
            "proof": "acceptance",
            "state": "unverified",
            "proofs": [],
        },
    ]
