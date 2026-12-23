"""`research import --requests` prints a patch of unreviewed findings and writes nothing."""

import json

import pytest

from etat_major.cli import main
from etat_major.records import load_research
from request_support import LIST, import_args, imported, snapshot, write

RECORD = "research/0008-feature-requests.md"


def _load(workspace):
    return load_research(workspace / RECORD)


def test_list_import_is_a_patch_and_writes_nothing(workspace_dir, tmp_path, capsys):
    source = write(tmp_path, "requests.txt", LIST)
    before = snapshot(workspace_dir)
    assert main(import_args(source, workspace_dir)) == 0
    assert f"+++ b/{RECORD}" in capsys.readouterr().out
    assert snapshot(workspace_dir) == before


def test_each_request_keeps_source_and_date_or_is_unsourced(workspace_dir, tmp_path, capsys):
    imported(workspace_dir, write(tmp_path, "r.txt", LIST), capsys)
    record = _load(workspace_dir)
    one, two, three, four = record.findings
    assert (one.source, one.request.requested_on.isoformat()) == (
        "https://example.org/forum/1",
        "2026-01-02",
    )
    assert not record.is_unsourced(one)
    assert two.source == "https://example.org/forum/2" and record.is_unsourced(two)
    assert three.request.origin == "support call"
    assert three.request.requested_on.isoformat() == "2026-02-03"
    assert record.is_unsourced(three) and record.is_unsourced(four)


def test_everything_is_unreviewed_and_nothing_is_grouped_or_linked(workspace_dir, tmp_path, capsys):
    same = "- Dark mode\n- Dark mode\n"
    feature = workspace_dir / "features/netlens/0031-latency-graph.md"
    before = feature.read_bytes()
    patch = imported(workspace_dir, write(tmp_path, "r.txt", same), capsys)
    record = _load(workspace_dir)
    assert (record.status, record.reviewed_by) == ("unreviewed", None)
    assert [f.evidence for f in record.findings] == ["unverified", "unverified"]
    assert all(f.request.same_as is None for f in record.findings)
    assert "same_as" not in patch and "features/" not in patch
    assert feature.read_bytes() == before


def test_csv_export_keeps_dates_and_ignores_other_columns(workspace_dir, tmp_path, capsys):
    text = (
        "﻿number,title,created_by,created_at,url\r\n"
        '1,"Dark mode, please",Jane Doe,2026-01-02T10:00:00Z,https://example.org/p/1\r\n'
        "\r\n"
        "2,Export to CSV,John Roe,,\r\n"
    )
    patch = imported(workspace_dir, write(tmp_path, "export.csv", text), capsys)
    first, second = _load(workspace_dir).findings
    assert first.text == "Dark mode, please"
    assert first.request.requested_on.isoformat() == "2026-01-02"
    assert second.source is None and second.request.requested_on is None
    assert "Jane" not in patch and "Roe" not in patch


def test_json_export_reads_gh_issue_list_shape(workspace_dir, tmp_path, capsys):
    rows = [
        {
            "title": "Dark mode",
            "url": "https://example.org/issues/1",
            "createdAt": "2026-01-02T10:00:00Z",
            "author": {"login": "someone"},
        }
    ]
    patch = imported(workspace_dir, write(tmp_path, "issues.json", json.dumps(rows)), capsys)
    (finding,) = _load(workspace_dir).findings
    assert finding.source == "https://example.org/issues/1"
    assert "someone" not in patch


def test_same_url_with_two_dates_keeps_both(workspace_dir, tmp_path, capsys):
    text = (
        "- One | https://example.org/t | 2026-01-01\n- Two | https://example.org/t | 2026-02-02\n"
    )
    imported(workspace_dir, write(tmp_path, "r.txt", text), capsys)
    dates = [f.request.requested_on.isoformat() for f in _load(workspace_dir).findings]
    assert dates == ["2026-01-01", "2026-02-02"]


def test_personal_data_is_redacted(workspace_dir, tmp_path, capsys):
    text = (
        "- Jane <jane.doe@example.com> wants dark mode, call +41 79 123 45 67 or ask @janedoe"
        " | jane.doe@example.com | 2026-01-02\n"
        "- Sync with bob%40example.net | https://example.org/u?mail=bob%40example.net |"
        " 2026-01-02\n"
        "- Mail ｊｏ@example.com, (555) 123-4567, 10.1.2.3, mailto:a.b+c@example.co.uk\n"
    )
    patch = imported(workspace_dir, write(tmp_path, "r.txt", text), capsys)
    for leaked in (
        "jane.doe",
        "@example",
        "janedoe",
        "79 123",
        "bob",
        "123-4567",
        "10.1.2.3",
        "a.b+c",
        "ｊｏ",
    ):
        assert leaked not in patch
    assert "[redacted email]" in patch and "[redacted phone]" in patch
    second = _load(workspace_dir).findings[1]
    assert second.source == "https://example.org/u"


def test_dates_and_versions_are_not_redacted(workspace_dir, tmp_path, capsys):
    text = "- Since 2026-01-02 version 1.2.3 scans 65536 hosts in 100-200 ms\n"
    imported(workspace_dir, write(tmp_path, "r.txt", text), capsys)
    assert _load(workspace_dir).findings[0].text == text[2:-1]


BAD = {
    "empty.txt": "\n\n",
    "many.txt": "- x\n" * 51,
    "long.txt": "- " + "x" * 501 + "\n",
    "huge.txt": "x" * (1024 * 1024 + 1),
    "parts.txt": "- a | b | 2026-01-01 | d\n",
    "date.txt": "- a | https://example.org | yesterday\n",
    "calendar.txt": "- a | | 2026-02-30\n",
    "creds.txt": "- a | https://user:pw@example.org/x | 2026-01-01\n",
    "host.txt": "- a | https:///x | 2026-01-01\n",
    "control.txt": "- a \x1b[31m b\n",
    "angle.txt": "- a <script> b\n",
    "blank.txt": "- | https://example.org | 2026-01-01\n",
    "header.csv": "a,b\n1,2\n",
    "ragged.csv": "title,url\nx\n",
    "quote.csv": 'title\n"x"y\n',
    "open.csv": 'title\n"x\n',
    "field.csv": "title\n" + "x" * 200_000 + "\n",
    "object.json": '{"title": "x"}',
    "deep.json": "[" * 100_000,
    "duplicate.json": '[{"title": "a", "title": "b"}]',
    "number.json": '[{"title": 5}]',
    "bignum.json": "[" + "9" * 10_000 + "]",
    "surrogate.json": '[{"title": "a \\ud800"}]',
    "row.json": "[1]",
    "broken.json": "[{",
}


@pytest.mark.parametrize("name", sorted(BAD))
def test_bad_input_is_refused_without_a_traceback(workspace_dir, tmp_path, capsys, name):
    before = snapshot(workspace_dir)
    assert main(import_args(write(tmp_path, name, BAD[name]), workspace_dir)) == 2
    captured = capsys.readouterr()
    assert captured.out == "" and captured.err.startswith("error: ")
    assert "Traceback" not in captured.err and len(captured.err) < 600
    assert snapshot(workspace_dir) == before


def test_non_utf8_symlink_and_directory_are_refused(workspace_dir, tmp_path, capsys):
    binary = tmp_path / "bin.txt"
    binary.write_bytes(b"\xff\xfe\x00")
    link = tmp_path / "link.txt"
    link.symlink_to(write(tmp_path, "real.txt", LIST))
    for source in (binary, link, tmp_path, tmp_path / "absent.txt"):
        assert main(import_args(source, workspace_dir)) == 2
        assert capsys.readouterr().err.startswith("error: ")


def test_used_id_is_refused(workspace_dir, tmp_path, capsys):
    source = write(tmp_path, "r.txt", LIST)
    assert main(import_args(source, workspace_dir, "--id", "0007")) == 2
    assert "already exists" in capsys.readouterr().err


def test_imported_record_validates_with_the_workspace(workspace_dir, tmp_path, capsys):
    imported(workspace_dir, write(tmp_path, "r.txt", "- Only unsourced\n"), capsys)
    assert main(["workspace", "validate", "--workspace", str(workspace_dir)]) == 0


def test_a_person_record_without_sources_or_requests_is_still_refused(tmp_path):
    path = write(
        tmp_path,
        "0009-x.md",
        "---\nid: '0009'\ntitle: t\nstatus: unreviewed\nprovenance: human\nsources: []\n---\n",
    )
    with pytest.raises(ValueError, match="at least 1"):
        load_research(path)
