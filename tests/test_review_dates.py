"""Confirming a source date on a record that a real `research import --requests` wrote."""

import json
from datetime import date

import pytest

from etat_major.cli import main
from etat_major.records import load_research
from etat_major.workspace import load_workspace
from patch_support import apply_patch
from request_support import imported, write

URL = "https://example.org/forum/1"
ROWS = f"- Dark mode | {URL} | 2026-01-02\n- Dark mode please | {URL}\n"
RECORD = "research/0008-feature-requests.md"


@pytest.fixture(params=["quoted", "native"])
def ws(request, workspace_dir, tmp_path, capsys):
    """Two requests with one URL, of which only the first has a date."""
    imported(workspace_dir, write(tmp_path, "r.txt", ROWS), capsys)
    path = workspace_dir / RECORD
    text = path.read_text()
    assert "date: '2026-01-02'" in text  # what the importer stores
    if request.param == "native":
        path.write_text(text.replace("'2026-01-02'", "2026-01-02"))
    return workspace_dir


def _review(ws, tmp_path, capsys, **given):
    assert main(["research", "review", "revision", "0008", "--workspace", str(ws)]) == 0
    data = {
        "schema": "etat-major/research-review-proposal@1",
        "research": "0008",
        "base": capsys.readouterr().out.strip(),
        "reviewer": "Jordan",
        "reviewed_on": "2026-12-18",
        "findings": [{"id": "f2", "evidence": "firsthand", **given}],
    }
    path = write(tmp_path, "review.json", json.dumps(data))
    return main(["research", "review", "propose", str(path), "--workspace", str(ws)])


def test_confirming_the_recorded_date_is_accepted(ws, tmp_path, capsys):
    assert _review(ws, tmp_path, capsys, date="2026-01-02") == 0
    apply_patch(ws, capsys.readouterr().out)
    record = load_research(ws / RECORD)
    assert [(s.url, s.date) for s in record.sources] == [(URL, date(2026, 1, 2))]
    assert not record.is_unsourced(record.findings[1])
    assert (record.status, record.reviewed_by) == ("unreviewed", "Jordan")
    assert not load_workspace(ws, validate_all=True).issues


@pytest.mark.parametrize(
    ("given", "reason"),
    [
        ({"date": "2026-01-03"}, "differs from the recorded source date"),
        ({}, "a person must confirm the source date"),
    ],
)
def test_another_date_or_none_is_refused(ws, tmp_path, capsys, given, reason):
    assert _review(ws, tmp_path, capsys, **given) == 2
    out, err = capsys.readouterr()
    assert out == "" and reason in err
