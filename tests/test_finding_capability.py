"""The optional `capability` of a finding: answer format, record, review and Discover."""

import json
from pathlib import Path

import pytest

from etat_major.cli import main
from etat_major.discover_html import render
from etat_major.discover_view import build_discover, discover_payload
from etat_major.records import load_research
from etat_major.research_review import research_revision
from etat_major.taskfile import TaskFileError
from etat_major.workspace import load_workspace
from patch_support import apply_patch
from test_discover_export import _errors
from test_research_import import answer_file, run_import
from test_research_review import IMPORTED

ANSWER = (Path(__file__).parent / "fixtures" / "research" / "comparison.md").read_text()
CAPABILITY = "Capability: Background scan"
LONGEST = ("ab " * 27)[:80]
# Digests computed by the code before the field existed (commit 586b448).
DEMO_REVISION = "30ff88f23fa07983"
IMPORTED_REVISION = "8ce47ab9df5f2ead"


def _imported(workspace, tmp_path, text=ANSWER, record_id="0008"):
    assert run_import(workspace, answer_file(tmp_path, text), record_id) == 0
    return workspace / "research" / f"{record_id}-chatgpt-research.md"


def _record(workspace, old, new):
    path = workspace / "research" / "0008-chatgpt-research.md"
    path.write_text(IMPORTED.replace(old, new, 1))
    return path


def _with_capability(workspace, value):
    return _record(workspace, "- id: f1\n", f"- id: f1\n  capability: {value}\n")


def test_import_keeps_capabilities_and_flags_unsourced_cells(workspace_dir, tmp_path):
    artifact = load_research(_imported(workspace_dir, tmp_path))
    assert (artifact.status, artifact.provenance) == ("unreviewed", "ai-generated")
    assert [f.capability for f in artifact.findings] == [
        "Background scan",
        "Background scan",
        "CSV/JSON export",
        "CSV/JSON export",
        None,
    ]
    flags = [artifact.is_unsourced(f) for f in artifact.findings]
    assert flags == [False, False, True, True, False]
    assert [f.evidence for f in artifact.findings[2:4]] == ["unverified", "unverified"]


@pytest.mark.parametrize("value", ["", " ", " not found"])
def test_an_empty_capability_is_not_stored(tmp_path, value):
    path = _imported(tmp_path, tmp_path, ANSWER.replace(CAPABILITY, f"Capability:{value}", 1))
    assert load_research(path).findings[0].capability is None
    assert path.read_text().count("capability:") == 3


@pytest.mark.parametrize(
    "value",
    [
        LONGEST + "x",
        "\x1b[31mscan",
        "scan\u202escan",
        "scan\u2028scan",
        "<img src=x>",
        "see /srv/private",
        "password: hunter2",
        "worker.internal.example",
        "ｌｏｃａｌｈｏｓｔ",
        "git@host:org/repo.git",
    ],
)
def test_import_refuses_hostile_or_oversized_capabilities(tmp_path, capsys, value):
    answer = answer_file(tmp_path, ANSWER.replace(CAPABILITY, f"Capability: {value}", 1))
    assert run_import(tmp_path, answer) == 2
    error = capsys.readouterr().err
    assert "field 'Capability'" in error and "line 9" in error
    assert value not in error
    assert not (tmp_path / "research").exists()


def test_errors_after_a_capability_line_name_the_right_line(tmp_path, capsys):
    answer = answer_file(tmp_path, ANSWER.replace("Date: 2026-08-19", "Date: 2026-02-30"))
    assert run_import(tmp_path, answer) == 2
    error = capsys.readouterr().err
    assert "field 'Date'" in error and "line 14" in error


def test_a_repeated_or_misplaced_capability_is_refused(tmp_path, capsys):
    twice = ANSWER.replace(CAPABILITY, f"{CAPABILITY}\n{CAPABILITY}", 1)
    assert run_import(tmp_path, answer_file(tmp_path, twice)) == 2
    assert "line 10" in capsys.readouterr().err
    early = ANSWER.replace("Source URL:", f"{CAPABILITY}\nSource URL:", 1)
    assert run_import(tmp_path, answer_file(tmp_path, early)) == 2
    assert "line 3: expected Source URL:" in capsys.readouterr().err


@pytest.mark.parametrize("value", [LONGEST, "Export: CSV/JSON", "Node.js add-ons", "Écran éteint"])
def test_ordinary_capabilities_are_accepted(tmp_path, value):
    path = _imported(tmp_path, tmp_path, ANSWER.replace(CAPABILITY, f"Capability: {value}", 1))
    assert load_research(path).findings[0].capability == value


@pytest.mark.parametrize(
    "value", [f'"{"x" * 81}"', '""', '"  "', r'"a\u001bb"', r'"a\nb"', "5", "[a]"]
)
def test_a_record_refuses_an_invalid_capability_by_field(workspace_dir, value):
    path = _with_capability(workspace_dir, value)
    with pytest.raises(TaskFileError) as error:
        load_research(path)
    assert error.value.field == "findings.0.capability"
    assert "\x1b" not in str(error.value)


def test_records_without_the_field_keep_their_revision(workspace_dir):
    demo = load_research(workspace_dir / "research" / "0007-android-network-tools.md")
    assert research_revision(demo) == DEMO_REVISION
    plain = load_research(_record(workspace_dir, "", ""))
    assert research_revision(plain) == IMPORTED_REVISION
    labelled = load_research(_with_capability(workspace_dir, "Background scan"))
    assert research_revision(labelled) != IMPORTED_REVISION


def test_a_source_review_keeps_the_capability(workspace_dir, tmp_path, capsys):
    path = _with_capability(workspace_dir, "Background scan")
    proposal = {
        "schema": "etat-major/research-review-proposal@1",
        "research": "0008",
        "base": research_revision(load_research(path)),
        "reviewer": "Jordan",
        "reviewed_on": "2026-12-18",
        "findings": [{"id": "f1", "evidence": "author"}],
    }
    file = tmp_path / "review.json"
    file.write_text(json.dumps(proposal))
    assert (
        main(["research", "review", "propose", str(file), "--workspace", str(workspace_dir)]) == 0
    )
    apply_patch(workspace_dir, capsys.readouterr().out)
    finding = load_research(path).findings[0]
    assert (finding.capability, finding.evidence) == ("Background scan", "author")


def test_discover_page_shows_the_capability_and_flags_unsourced_cells(workspace_dir, tmp_path):
    _imported(workspace_dir, tmp_path)
    html = render(build_discover(load_workspace(workspace_dir)))
    article = html.split('id="research-0008"', 1)[1].split("</article>", 1)[0]
    items = article.split("<ul>", 1)[1].split("</li>")
    assert "Capability: Background scan" in items[0] and ">sourced<" in items[0]
    assert "Capability: CSV/JSON export" in items[2] and ">unsourced<" in items[2]
    assert "Capability:" not in items[4]


def test_discover_page_escapes_and_redacts_a_hand_edited_capability(workspace_dir):
    _with_capability(workspace_dir, '"<b>x</b> /srv/private"')
    html = render(build_discover(load_workspace(workspace_dir)))
    assert "Capability: &lt;b&gt;x" in html and "<b>x" not in html
    assert "/srv/private" not in html


def test_the_discover_export_is_unchanged(workspace_dir):
    _record(workspace_dir, "", "")
    before = discover_payload(build_discover(load_workspace(workspace_dir)))
    _with_capability(workspace_dir, "Background scan")
    after = discover_payload(build_discover(load_workspace(workspace_dir)))
    assert after == before
    assert "capability" not in json.dumps(after)
    assert _errors(after) == []


def test_the_contract_describes_the_field():
    root = Path(__file__).parents[1] / "docs"
    contract = (root / "contracts" / "research-answer-format.md").read_text()
    assert "Not verified:\nCapability:" in contract and "80 characters" in contract
    assert "capability" in (root / "TRACEABILITY.md").read_text()
