"""`research review propose` prepares a human source review as a patch and writes nothing."""

import json

import pytest

from etat_major.cli import main
from etat_major.records import load_research
from etat_major.workspace import load_workspace
from patch_support import apply_patch

SCHEMA = "etat-major/research-review-proposal@1"
IMPORTED = """---
id: '0008'
title: ChatGPT research
status: unreviewed
provenance: ai-generated
sources:
- url: https://example.org/a
  date: 2026-09-14
  kind: reddit
  evidence: firsthand
findings:
- id: f1
  text: Dated and sourced.
  source: https://example.org/a
  evidence: firsthand
- id: f2
  text: Source without a date.
  source: https://example.org/b
  source_date_missing: true
  evidence: unverified
- id: f3
  text: No source at all.
  evidence: unverified
collected_by: chatgpt
---
"""


@pytest.fixture
def ws(workspace_dir):
    (workspace_dir / "research/0008-chatgpt-research.md").write_text(IMPORTED)
    return workspace_dir


def _revision(ws, capsys, rid="0008"):
    assert main(["research", "review", "revision", rid, "--workspace", str(ws)]) == 0
    return capsys.readouterr().out.strip()


def _proposal(base, findings=None, **over):
    data = {
        "schema": SCHEMA,
        "research": "0008",
        "base": base,
        "reviewer": "Jordan",
        "reviewed_on": "2026-12-18",
        "findings": findings if findings is not None else [{"id": "f1", "evidence": "author"}],
    }
    return {**data, **over}


def _run(ws, tmp_path, proposal):
    path = tmp_path / "review.json"
    path.write_text(json.dumps(proposal))
    return main(["research", "review", "propose", str(path), "--workspace", str(ws)])


def _snapshot(root):
    return {p: p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def test_revision_is_stable_and_changes_with_the_record(ws, capsys):
    first = _revision(ws, capsys)
    assert len(first) == 16 and first == _revision(ws, capsys)
    (ws / "research/0008-chatgpt-research.md").write_text(IMPORTED.replace("Dated", "Cited"))
    assert _revision(ws, capsys) != first


def test_review_patch_records_reviewer_date_and_evidence_and_writes_nothing(ws, tmp_path, capsys):
    base = _revision(ws, capsys)
    before = _snapshot(ws)
    assert _run(ws, tmp_path, _proposal(base)) == 0
    patch = capsys.readouterr().out
    assert "+++ b/research/0008-chatgpt-research.md" in patch
    assert "+reviewed_by: Jordan" in patch and "+reviewed_on: 2026-12-18" in patch
    assert "-  evidence: firsthand" in patch and "+  evidence: author" in patch
    assert _snapshot(ws) == before


def test_the_patch_never_flips_status_and_applies_to_a_valid_workspace(ws, tmp_path, capsys):
    base = _revision(ws, capsys)
    _run(ws, tmp_path, _proposal(base))
    text = capsys.readouterr().out
    assert "status:" not in "".join(line for line in text.splitlines() if line[:1] in "+-")
    apply_patch(ws, text)
    artifact = load_research(ws / "research/0008-chatgpt-research.md")
    assert artifact.status == "unreviewed"
    assert (artifact.reviewed_by, str(artifact.reviewed_on)) == ("Jordan", "2026-12-18")
    assert not load_workspace(ws, validate_all=True).issues


def test_a_person_supplies_the_missing_date_for_a_sourced_finding(ws, tmp_path, capsys):
    base = _revision(ws, capsys)
    finding = {"id": "f2", "evidence": "secondhand", "date": "2026-10-01", "kind": "article"}
    assert _run(ws, tmp_path, _proposal(base, [finding])) == 0
    apply_patch(ws, capsys.readouterr().out)
    artifact = load_research(ws / "research/0008-chatgpt-research.md")
    second = artifact.findings[1]
    assert second.source_date_missing is None and second.evidence == "secondhand"
    assert not artifact.is_unsourced(second)
    assert [str(s.date) for s in artifact.sources] == ["2026-09-14", "2026-10-01"]


def test_stale_base_is_refused_with_exit_1(ws, tmp_path, capsys):
    assert _run(ws, tmp_path, _proposal("0" * 16)) == 1
    assert capsys.readouterr().err.count("stale") == 1


@pytest.mark.parametrize(
    ("finding", "needle"),
    [
        ({"id": "f3", "evidence": "author"}, "unsourced"),
        ({"id": "f3", "evidence": "unverified", "date": "2026-10-01"}, "unsourced"),
        ({"id": "f2", "evidence": "author"}, "date"),
        ({"id": "f1", "evidence": "author", "date": "2026-01-01"}, "date"),
        ({"id": "f9", "evidence": "author"}, "finding"),
        ({"id": "f1", "evidence": "verified"}, "evidence"),
        ({"id": "f2", "evidence": "author", "date": "2026-13-40"}, "date"),
    ],
)
def test_review_cannot_make_an_unsourced_finding_sourced(ws, tmp_path, capsys, finding, needle):
    base = _revision(ws, capsys)
    assert _run(ws, tmp_path, _proposal(base, [finding])) == 2
    assert needle in capsys.readouterr().err


@pytest.mark.parametrize(
    "over",
    [
        {"status": "reviewed"},
        {"reviewer": ""},
        {"reviewer": "a@b.example"},
        {"reviewed_on": "18/12/2026"},
        {"schema": "etat-major/research-review-proposal@2"},
        {"research": "9999"},
        {"findings": []},
    ],
)
def test_invalid_proposals_are_usage_errors(ws, tmp_path, capsys, over):
    base = _revision(ws, capsys)
    assert _run(ws, tmp_path, _proposal(base, **over)) == 2
    err = capsys.readouterr().err
    assert err.startswith("error:") and "Traceback" not in err and str(tmp_path) not in err


def test_a_superseded_record_cannot_be_reviewed(ws, tmp_path, capsys):
    path = ws / "research/0008-chatgpt-research.md"
    path.write_text(IMPORTED.replace("status: unreviewed", "status: superseded"))
    assert _run(ws, tmp_path, _proposal(_revision(ws, capsys))) == 2
    assert "superseded" in capsys.readouterr().err


def test_a_proposal_that_changes_nothing_is_refused(ws, tmp_path, capsys):
    base = _revision(ws, capsys)
    first = _proposal(base)
    _run(ws, tmp_path, first)
    apply_patch(ws, capsys.readouterr().out)
    again = _proposal(_revision(ws, capsys), [{"id": "f1", "evidence": "author"}])
    assert _run(ws, tmp_path, again) == 2
    assert "does not change" in capsys.readouterr().err


@pytest.mark.parametrize(
    "mangle", [lambda t: t.rstrip("\n"), lambda t: t.replace("\n", "\r\n")], ids=["no-eol", "crlf"]
)
def test_a_record_git_cannot_patch_is_refused_naming_the_file(ws, tmp_path, capsys, mangle):
    path = ws / "research/0008-chatgpt-research.md"
    base = _revision(ws, capsys)
    path.write_bytes(mangle(IMPORTED).encode())
    assert _run(ws, tmp_path, _proposal(base)) == 2
    err = capsys.readouterr().err
    assert "0008-chatgpt-research.md" in err and "newline" in err
