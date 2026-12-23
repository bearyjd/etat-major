import pytest

from etat_major.cli import main
from etat_major.junit_xml import load_junit
from etat_major.taskfile import TaskFileError
from junit_support import FEATURE, ITEM, REAL, REVISION, case, prop, suite, write

A, B = "a" * 40, "b" * 40


def refused(path, field):
    with pytest.raises(TaskFileError) as caught:
        load_junit(path)
    assert caught.value.field_name == field
    assert str(path.parent) not in str(caught.value)


def test_real_pytest_file_gives_results_names_and_revision():
    report = load_junit(REAL)
    assert report.tests_read == 6
    assert [(t.name, t.result, t.refs) for t in report.tests] == [
        ("test_scan.test_latency_updates", "passed", (f"{FEATURE}#a1",)),
        ("test_scan.test_history_survives_rotation", "failed", (f"{FEATURE}#a2",)),
        ("test_scan.test_skipped", "skipped", (f"{FEATURE}#a2",)),
        ("test_scan.test_param[feature:netlens/0031#zz]", "passed", (f"{FEATURE}#zz",)),
        ("test_scan.test_teardown_error", "failed", (f"{FEATURE}#a1",)),
    ]
    assert {t.revision for t in report.tests} == {"1" * 40}


@pytest.mark.parametrize(
    "document",
    [
        "<!DOCTYPE testsuites><testsuites/>",
        '<!DOCTYPE testsuites SYSTEM "file:///etc/passwd"><testsuites/>',
        '<!DOCTYPE t [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;">]><testsuites>&b;</testsuites>',
        '<!DOCTYPE t [<!ENTITY % x SYSTEM "http://example.invalid/x">%x;]><testsuites/>',
    ],
)
def test_document_types_and_entities_are_refused(tmp_path, document):
    path = tmp_path / "junit.xml"
    path.write_text(document)
    refused(path, "DOCTYPE")


@pytest.mark.parametrize(
    "document",
    [
        "",
        "<testsuites>",
        "<testsuites></testsuite>",
        "<testsuites/><testsuites/>",
        "<testsuites>&undeclared;</testsuites>",
        "<testsuites>\0</testsuites>",
        "not xml",
    ],
)
def test_malformed_xml_is_refused(tmp_path, document):
    path = tmp_path / "junit.xml"
    path.write_text(document)
    refused(path, "xml")


def test_nesting_is_bounded(tmp_path):
    deep = "<x>" * 40 + "</x>" * 40
    refused(write(tmp_path / "junit.xml", deep), "depth")
    fine = "<x>" * 31 + "</x>" * 31
    assert load_junit(write(tmp_path / "fine.xml", fine)).tests == ()


def test_oversized_and_non_utf8_files_are_refused(tmp_path):
    path = write(tmp_path / "junit.xml", " " * (8 * 1024 * 1024))
    refused(path, "file")
    path.write_text("<testsuites/>", encoding="utf-16")
    refused(path, "file")


def test_too_many_tests_or_names_are_refused(tmp_path, monkeypatch):
    monkeypatch.setattr("etat_major.junit_xml._MAX_ENTRIES", 2)
    path = tmp_path / "junit.xml"
    refused(write(path, suite(*[case("t")] * 3)), "testcase")
    refused(write(path, suite(case("t", "x", "y", "z"))), ITEM)


def test_symlinked_file_or_folder_and_special_files_are_refused(tmp_path):
    folder = tmp_path / "real"
    folder.mkdir()
    write(folder / "junit.xml", suite())
    (tmp_path / "linked").symlink_to(folder, target_is_directory=True)
    (tmp_path / "junit.xml").symlink_to(folder / "junit.xml")
    refused(tmp_path / "junit.xml", "file")
    refused(tmp_path / "linked" / "junit.xml", "file")
    refused(folder, "file")
    refused(tmp_path / "missing.xml", "file")


@pytest.mark.parametrize(
    ("body", "field"),
    [
        (suite(case("t", f"{FEATURE}#a1", revision="abc1234")), REVISION),
        (suite(case("t", f"{FEATURE}#a1", revision=A), revision=B), REVISION),
        (suite(case("t", result=prop(ITEM, "x"))), ITEM),
        (
            suite(case("t", result=f"<properties>{prop('etat-major.x', 'y')}</properties>")),
            "property",
        ),
        (suite(case("t", result=case("inner"))), "testcase"),
    ],
)
def test_unclear_structure_is_refused(tmp_path, body, field):
    refused(write(tmp_path / "junit.xml", body), field)


def test_root_must_be_junit(tmp_path):
    path = tmp_path / "junit.xml"
    path.write_text("<html/>")
    refused(path, "root")


def test_revision_comes_from_the_nearest_statement_even_after_the_test(tmp_path):
    late = f"<properties>{prop(REVISION, B.upper())}</properties>"
    path = write(
        tmp_path / "junit.xml",
        suite(case("one", "x"), revision=A),
        suite(case("two", "x"), late),
        suite(case("three", "x")),
    )
    assert [t.revision for t in load_junit(path).tests] == [A, B, None]
    with pytest.raises(TaskFileError, match="two different revisions"):
        load_junit(path, revision=A)


@pytest.mark.parametrize(
    ("attributes", "result", "expected"),
    [
        ('status="run" result="completed"', "", "passed"),
        ('status="notrun" result="suppressed"', "", "skipped"),
        ('status="failed"', "", "failed"),
        ('status="weird"', "", "unverified"),
        ('status="run"', "<error/>", "failed"),
        ("", "<skipped/><failure/>", "failed"),
        ("", "<system-out>failure</system-out>", "passed"),
    ],
)
def test_result_never_reads_as_a_pass_without_support(tmp_path, attributes, result, expected):
    body = case("t", "x", attributes=attributes, result=result)
    [test] = load_junit(write(tmp_path / "junit.xml", suite(body))).tests
    assert test.result == expected


@pytest.mark.parametrize("command", ["serve", "export planning --json"])
def test_supplied_revision_is_checked_at_startup(workspace_dir, tmp_path, capsys, command):
    base = [*command.split(), "--workspace", str(workspace_dir), "--project", "netlens"]
    assert main([*base, "--junit-revision", A]) == 2
    assert "junit-revision" in capsys.readouterr().err
    junit = write(tmp_path / "junit.xml", suite())
    assert main([*base, "--junit", str(junit), "--junit-revision", "HEAD"]) == 2
    captured = capsys.readouterr()
    assert "junit-revision" in captured.err and captured.out == ""
