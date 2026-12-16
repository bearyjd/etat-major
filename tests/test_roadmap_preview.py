"""Preview proposed workspace records without applying them."""

import json

import pytest

from etat_major.cli import main


@pytest.fixture
def proposal():
    return {
        "milestones": [
            {
                "id": "m4",
                "title": "Explain changes during a scan",
                "horizon": "next",
                "outcome": "Users see when a host changes reachability",
            }
        ],
        "features": [
            {
                "id": "0098",
                "title": "Local host event timeline",
                "problem": "Live latency overlooks reachability changes",
                "outcome": "See timeouts and recoveries alongside latency samples",
                "research": ["research:0007#f1"],
                "milestones": ["milestone:netlens/m4"],
                "acceptance": [{"id": "a1", "text": "Show both transitions in order"}],
            }
        ],
    }


def _run(workspace, path, proposal):
    path.write_text(json.dumps(proposal))
    return main(
        [
            "research",
            "roadmap-preview",
            str(path),
            "--project",
            "netlens",
            "--workspace",
            str(workspace),
        ]
    )


def test_preview_is_a_patch_with_proposed_records(workspace_dir, tmp_path, capsys, proposal):
    before = tuple(sorted(workspace_dir.rglob("*")))
    assert _run(workspace_dir, tmp_path / "proposal.json", proposal) == 0
    patch = capsys.readouterr().out
    assert "+++ b/milestones/netlens/m4-roadmap.md" in patch
    assert "+++ b/features/netlens/0098-roadmap.md" in patch
    assert "+status: proposed" in patch
    assert "+- milestone:netlens/m4" in patch
    assert tuple(sorted(workspace_dir.rglob("*"))) == before


@pytest.mark.parametrize(
    ("kind", "field", "value", "message"),
    [
        ("features", "accepted_by", "human", "unsupported field"),
        ("features", "id", "0031", "already exists"),
        ("milestones", "id", "m3", "already exists"),
        ("features", "milestones", ["milestone:other/m4"], "same project"),
        ("features", "research", ["research:0007#missing"], "does not resolve"),
        ("features", "title", "Read /srv/private", "sensitive content"),
        ("features", "title", "Read ~example/private", "sensitive content"),
        ("features", "title", "Read example-git:private/data", "sensitive content"),
    ],
)
def test_preview_rejects_invalid_fields(
    workspace_dir, tmp_path, capsys, proposal, kind, field, value, message
):
    proposal[kind][0][field] = value
    assert _run(workspace_dir, tmp_path / "proposal.json", proposal) != 0
    result = capsys.readouterr()
    assert not result.out
    assert "proposal.json" in result.err and field in result.err and message in result.err
    assert "/srv/private" not in result.err


def test_preview_refuses_duplicate_proposed_ids(workspace_dir, tmp_path, capsys, proposal):
    proposal["features"].append(proposal["features"][0])
    assert _run(workspace_dir, tmp_path / "proposal.json", proposal) != 0
    result = capsys.readouterr()
    assert not result.out
    assert "features.1.id" in result.err and "already exists" in result.err


def test_preview_refuses_symlink_record_directory(workspace_dir, tmp_path, capsys, proposal):
    target = workspace_dir / "features" / "netlens"
    outside = tmp_path / "other"
    target.rename(outside)
    target.symlink_to(outside, target_is_directory=True)
    assert _run(workspace_dir, tmp_path / "proposal.json", proposal) != 0
    result = capsys.readouterr()
    assert not result.out
    assert "features" in result.err and "cannot inspect" in result.err


@pytest.mark.parametrize(
    ("record", "section"),
    [
        ("research/0007-android-network-tools.md", "research"),
        ("milestones/netlens/m3-latency.md", "milestones"),
    ],
)
def test_preview_rejects_ambiguous_existing_links(
    workspace_dir, tmp_path, capsys, proposal, record, section
):
    original = workspace_dir / record
    prefix = original.name.split("-", 1)[0]
    original.with_name(f"{prefix}-duplicate.md").write_text(original.read_text())
    if section == "milestones":
        proposal["features"][0]["milestones"] = ["milestone:netlens/m3"]
    assert _run(workspace_dir, tmp_path / "proposal.json", proposal) != 0
    result = capsys.readouterr()
    assert not result.out
    assert f"features.0.{section}" in result.err and "ambiguous" in result.err


def test_preview_rejects_ambiguous_findings(workspace_dir, tmp_path, capsys, proposal):
    research = workspace_dir / "research/0007-android-network-tools.md"
    research.write_text(research.read_text().replace("id: f2", "id: f1"))
    assert _run(workspace_dir, tmp_path / "proposal.json", proposal) != 0
    result = capsys.readouterr()
    assert not result.out
    assert "features.0.research" in result.err and "ambiguous" in result.err


def test_preview_checks_project_collection_capacity(workspace_dir, tmp_path, capsys, proposal):
    collection = workspace_dir / "features"
    for index in range(2000):
        (collection / f"{index:04d}").touch()
    assert _run(workspace_dir, tmp_path / "proposal.json", proposal) != 0
    result = capsys.readouterr()
    assert not result.out
    assert "features" in result.err and "entry limit" in result.err


CHECKPOINTS = [
    {"id": "c1", "title": "Timeout rows render", "proof": "pr"},
    {"id": "c2", "title": "Recovery marker accepted", "proof": "acceptance"},
]


def test_preview_includes_milestone_checkpoints(workspace_dir, tmp_path, capsys, proposal):
    proposal["milestones"][0]["checkpoints"] = CHECKPOINTS
    assert _run(workspace_dir, tmp_path / "proposal.json", proposal) == 0
    patch = capsys.readouterr().out
    assert "+checkpoints:" in patch
    assert "+  title: Timeout rows render" in patch
    assert "+  proof: acceptance" in patch
    assert "status" not in patch.split("+++ b/features")[0]


@pytest.mark.parametrize(
    ("checkpoints", "message"),
    [
        ([{"id": "c1", "title": "x", "proof": "estimate"}], "invalid value"),
        ([{"id": "c1", "title": "x", "proof": "pr", "done": "yes"}], "checkpoints array"),
        ([{"id": "c1", "title": "x"}], "checkpoints array"),
        ({"id": "c1", "title": "x", "proof": "pr"}, "checkpoints array"),
        ([[{"id": "c1", "title": "x", "proof": "pr"}]], "checkpoints array"),
        (
            [{"id": "c1", "title": "x", "proof": "pr"}, {"id": "c1", "title": "y", "proof": "pr"}],
            "invalid value",
        ),
        ([{"id": "c1", "title": "Read /srv/private", "proof": "pr"}], "sensitive content"),
    ],
)
def test_preview_rejects_invalid_checkpoints(
    workspace_dir, tmp_path, capsys, proposal, checkpoints, message
):
    proposal["milestones"][0]["checkpoints"] = checkpoints
    assert _run(workspace_dir, tmp_path / "proposal.json", proposal) != 0
    result = capsys.readouterr()
    assert not result.out
    assert "milestones.0.checkpoints" in result.err and message in result.err


def test_milestone_without_checkpoints_still_loads(workspace_dir):
    from etat_major.planning import parse_milestone

    path = next((workspace_dir / "milestones" / "netlens").glob("m3-*.md"))
    assert parse_milestone(path).checkpoints == ()


def test_project_brief_asks_for_checkpoints():
    from etat_major.research_brief import _PROJECT_QUESTIONS

    assert "checkpoints" in _PROJECT_QUESTIONS
    text = " ".join(_PROJECT_QUESTIONS.split())
    assert "proof is one of commit, pr, check, release or acceptance" in text


def test_accents_are_readable_and_unclear_characters_stay_escaped(
    workspace_dir, tmp_path, capsys, proposal
):
    proposal["features"][0]["title"] = "Chronologie des événements à l'état"
    proposal["features"][0]["problem"] = "Latence visible\u00a0: prête\u202f?"
    assert _run(workspace_dir, tmp_path / "p.json", proposal) == 0
    patch = capsys.readouterr().out
    assert "+title: Chronologie des événements à l'état\n" in patch
    assert '+problem: "Latence visible\\_: prête\\u202F?"\n' in patch


def test_schema_key_is_accepted_and_patch_is_identical(workspace_dir, tmp_path, capsys, proposal):
    assert _run(workspace_dir, tmp_path / "legacy.json", proposal) == 0
    legacy = capsys.readouterr().out
    keyed = {"schema": "etat-major/roadmap-proposal@1", **proposal}
    assert _run(workspace_dir, tmp_path / "keyed.json", keyed) == 0
    assert capsys.readouterr().out == legacy != ""


def test_missing_schema_key_still_works_as_legacy(workspace_dir, tmp_path, capsys, proposal):
    assert "schema" not in proposal
    assert _run(workspace_dir, tmp_path / "proposal.json", proposal) == 0
    assert "+++ b/milestones/netlens/m4-roadmap.md" in capsys.readouterr().out


@pytest.mark.parametrize(
    "value", ["etat-major/roadmap-proposal@2", "etat-major/milestone-proposal@1", "", None, 1, []]
)
def test_wrong_schema_value_or_type_is_refused_naming_the_field(
    workspace_dir, tmp_path, capsys, proposal, value
):
    assert _run(workspace_dir, tmp_path / "proposal.json", {"schema": value, **proposal}) != 0
    result = capsys.readouterr()
    assert "schema" in result.err and "etat-major/roadmap-proposal@1" in result.err
    assert result.out == ""
