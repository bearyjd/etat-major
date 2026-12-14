"""Propose a change to an existing milestone as a patch, never as a write."""

import json
from pathlib import Path

import pytest

from etat_major.cli import main
from etat_major.milestone_proposal import milestone_revision
from etat_major.planning import parse_milestone

BASE = "28792dccb53a3d68"


def _run(workspace, tmp_path, proposal, *, project="netlens"):
    path = tmp_path / "proposal.json"
    path.write_text(json.dumps(proposal))
    return main(
        ["milestone", "propose", str(path), "--project", project, "--workspace", str(workspace)]
    )


def _proposal(**changes):
    return {
        "schema": "etat-major/milestone-proposal@1",
        "milestone": "m3",
        "base": BASE,
        "set": changes or {"horizon": "next"},
    }


def _snapshot(root):
    return {p: p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def test_revision_matches_the_planning_export(workspace_dir):
    record = parse_milestone(next((workspace_dir / "milestones/netlens").glob("m3-*.md")))
    assert milestone_revision(record) == BASE


def test_horizon_change_is_a_patch_and_writes_nothing(workspace_dir, tmp_path, capsys):
    before = _snapshot(workspace_dir)
    assert _run(workspace_dir, tmp_path, _proposal()) == 0
    patch = capsys.readouterr().out
    assert "+++ b/milestones/netlens/m3-latency.md" in patch
    assert "-horizon: now" in patch and "+horizon: next" in patch
    assert _snapshot(workspace_dir) == before


def test_outcome_target_date_and_checkpoints_can_change(workspace_dir, tmp_path, capsys):
    changes = {
        "outcome": "Users see recent round-trip times",
        "target_date": None,
        "checkpoints": [{"id": "c1", "title": "Samples shown", "proof": "check"}],
    }
    assert _run(workspace_dir, tmp_path, _proposal(**changes)) == 0
    patch = capsys.readouterr().out
    assert "-target_date: 2027-03-01" in patch
    assert "+- id: c1" in patch and "+  proof: check" in patch


def test_a_changed_milestone_is_stale(workspace_dir, tmp_path, capsys):
    file = workspace_dir / "milestones/netlens/m3-latency.md"
    file.write_text(file.read_text().replace("horizon: now", "horizon: later"))
    assert _run(workspace_dir, tmp_path, _proposal()) == 1
    result = capsys.readouterr()
    assert not result.out and "stale" in result.err


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda p: p["set"].update(horizon="soon"), "invalid value"),
        (lambda p: p["set"].update(status="done"), "unsupported field"),
        (lambda p: p["set"].update(outcome="Read /srv/private"), "sensitive content"),
        (lambda p: p.update(schema="other@1"), "etat-major/milestone-proposal@1"),
        (lambda p: p.update(base="short"), "16-character"),
        (lambda p: p.update(milestone="m99"), "does not resolve"),
        (lambda p: p.update(set={}), "at least one field"),
        (lambda p: p["set"].update(horizon="now"), "does not change"),
        (lambda p: p.update(extra=1), "expected schema, milestone, base and set"),
    ],
)
def test_invalid_proposals_are_usage_errors(workspace_dir, tmp_path, capsys, mutate, message):
    proposal = _proposal()
    mutate(proposal)
    assert _run(workspace_dir, tmp_path, proposal) == 2
    result = capsys.readouterr()
    assert not result.out and message in result.err


def test_unsafe_project_is_rejected(workspace_dir, tmp_path, capsys):
    assert _run(workspace_dir, tmp_path, _proposal(), project="../x") == 2
    assert "safe project identifier" in capsys.readouterr().err


def test_duplicate_json_keys_are_rejected(workspace_dir, tmp_path, capsys):
    path = tmp_path / "p.json"
    path.write_text('{"schema":"a","schema":"b"}')
    code = main(
        [
            "milestone",
            "propose",
            str(path),
            "--project",
            "netlens",
            "--workspace",
            str(workspace_dir),
        ]
    )
    assert code == 2


def test_a_long_line_is_not_rewrapped(workspace_dir, tmp_path, capsys):
    file = workspace_dir / "milestones/netlens/m3-latency.md"
    long = "Users can see recent round-trip times for a host " * 4
    file.write_text(
        file.read_text().replace("Users can see recent round-trip times for a host", long.strip())
    )
    record = parse_milestone(file)
    proposal = _proposal(horizon="next")
    proposal["base"] = milestone_revision(record)
    assert _run(workspace_dir, tmp_path, proposal) == 0
    patch = capsys.readouterr().out
    assert patch.count("outcome:") == 1 and "\n+  " not in patch


def test_a_new_target_date_stays_an_unquoted_yaml_date(workspace_dir, tmp_path, capsys):
    assert _run(workspace_dir, tmp_path, _proposal(target_date="2027-04-02")) == 0
    patch = capsys.readouterr().out
    assert "+target_date: 2027-04-02" in patch and "'2027" not in patch


def test_an_impossible_date_is_a_usage_error(workspace_dir, tmp_path, capsys):
    assert _run(workspace_dir, tmp_path, _proposal(target_date="2027-02-31")) == 2
    assert "set.target_date" in capsys.readouterr().err


def test_a_hostile_milestone_file_name_is_refused_before_a_patch_header(tmp_path, capsys):
    from etat_major.milestone_proposal import _find

    root = tmp_path / "ws"
    folder = root / "milestones" / "netlens"
    folder.mkdir(parents=True)
    (folder / "m1-a b.md").write_text("---\nid: m1\ntitle: T\nhorizon: now\noutcome: O\n---\n")
    from etat_major.taskfile import TaskFileError

    with pytest.raises(TaskFileError, match="file name"):
        _find(root, "netlens", "m1", tmp_path / "p.json")


def _milestone_file(workspace):
    return next((workspace / "milestones/netlens").glob("m3-*.md"))


def test_the_record_is_read_once_and_the_patch_rests_on_that_text(
    workspace_dir, tmp_path, capsys, monkeypatch
):
    from etat_major import milestone_proposal, taskfile

    file = _milestone_file(workspace_dir)
    original = file.read_text()
    real = taskfile.read_text
    reads = []

    def reader(path, *args, **kwargs):
        text = real(path, *args, **kwargs)
        if Path(path).name == file.name:
            reads.append(1)
            # Another writer changes the record right after it is read.
            file.write_text(text.replace("horizon: now", "horizon: later"))
        return text

    monkeypatch.setattr(milestone_proposal, "read_text", reader)
    monkeypatch.setattr(taskfile, "read_text", reader)
    assert _run(workspace_dir, tmp_path, _proposal()) == 0
    patch = capsys.readouterr().out
    assert len(reads) == 1
    assert "-horizon: now" in patch
    removed = [
        line[1:] for line in patch.splitlines() if line.startswith("-") and line[:3] != "---"
    ]
    assert removed and all(line + "\n" in original for line in removed)


def test_accents_are_readable_and_unclear_characters_stay_escaped(workspace_dir, tmp_path, capsys):
    changes = {
        "outcome": "Latence visible à l'état — prêt",
        "checkpoints": [{"id": "c1", "title": "Prête\u00a0?", "proof": "check"}],
    }
    assert _run(workspace_dir, tmp_path, _proposal(**changes)) == 0
    patch = capsys.readouterr().out
    assert "+outcome: Latence visible à l'état — prêt\n" in patch
    assert '+  title: "Prête\\_?"\n' in patch


@pytest.mark.parametrize(
    ("whole", "partly"),
    [
        ("x" * 256, "x" * 257),
        ("The health route returns 200", "GET /health returns 200"),
    ],
    ids=["length", "redacted"],
)
def test_checkpoints_are_replaced_only_when_the_export_shows_them_as_stored(
    workspace_dir, tmp_path, capsys, whole, partly
):
    def stored_and_exported():
        capsys.readouterr()
        args = ["export", "planning", "--json", "--project", "netlens"]
        assert main([*args, "--workspace", str(workspace_dir)]) == 0
        (row,) = json.loads(capsys.readouterr().out)["roadmap"]["milestones"]
        stored = parse_milestone(file).checkpoints
        return [item.title for item in stored], [item["title"] for item in row["checkpoints"]]

    def propose(**changes):
        base = milestone_revision(parse_milestone(file))
        return _run(workspace_dir, tmp_path, {**_proposal(**changes), "base": base})

    file = _milestone_file(workspace_dir)
    new = [{"id": "c2", "title": "Samples shown", "proof": "check"}]
    block = "checkpoints:\n  - id: c1\n    title: {}\n    proof: check\n---\n"
    file.write_text(file.read_text().removesuffix("---\n") + block.format(whole))
    stored, exported = stored_and_exported()
    assert exported == stored
    assert propose(checkpoints=new) == 0
    assert capsys.readouterr().out

    file.write_text(file.read_text().replace(whole, partly))
    stored, exported = stored_and_exported()
    assert exported != stored
    assert propose(checkpoints=new) == 2
    result = capsys.readouterr()
    assert not result.out and "set.checkpoints" in result.err
    assert "as stored" in result.err and "edit the file in Git instead" in result.err
    # The rest of the record can still change.
    assert propose(horizon="next") == 0
