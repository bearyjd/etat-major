import json
from dataclasses import asdict

import pytest
from jsonschema import Draft202012Validator

from browser_support import Tab, launched, serving
from etat_major.acceptance_tests import ACCEPTANCE_TESTS_LABEL, MAX_BYTES, match_tests
from etat_major.cli import main
from etat_major.junit_xml import load_junit
from etat_major.planning_view import PlanningInputs, load_planning_view
from etat_major.records import Feature
from junit_support import FEATURE, REAL, case, suite, write
from test_planning_schema import _errors as planning_errors
from test_planning_web import client_for as client_for
from test_planning_web import planning_workspace as planning_workspace
from test_progress import History

OTHER = "b" * 40
SCHEMAS = REAL.parents[3] / "docs" / "contracts" / "schemas"
FAILURE, SKIPPED = "<failure/>", "<skipped/>"


def feature(*ids, project="netlens", number="0031"):
    items = [{"id": id_, "text": f"Text of {id_}"} for id_ in ids]
    data = {"id": number, "project": project, "title": "T", "status": "proposed"}
    return Feature.model_validate(data | {"acceptance": items})


def matched(tmp_path, features, *suites, current="a" * 40, **options):
    path = write(tmp_path / "junit.xml", *suites)
    return match_tests(features, load_junit(path), current, **options)


def states(found):
    return {row.item: row.state for row in found.items}


def test_every_case_reads_differently(tmp_path):
    head = "a" * 40
    ids = ("pass", "fail", "skip", "old", "norev", "none", "mixed", "odd")
    found = matched(
        tmp_path,
        [feature(*ids)],
        suite(
            case("p", f"{FEATURE}#pass"),
            case("f", f"{FEATURE}#fail", result=FAILURE),
            case("s", f"{FEATURE}#skip", result=SKIPPED),
            case("m1", f"{FEATURE}#mixed"),
            case("m2", f"{FEATURE}#mixed", result=FAILURE),
            case("o", f"{FEATURE}#odd", attributes='status="weird"'),
            case("z", f"{FEATURE}#nope"),
            revision=head,
        ),
        suite(case("o", f"{FEATURE}#old"), case("p-old", f"{FEATURE}#pass"), revision=OTHER),
        suite(case("n", f"{FEATURE}#norev")),
    )
    assert states(found) == {
        "pass": "passed",
        "fail": "failed",
        "skip": "skipped",
        "old": "other-revision",
        "norev": "unknown-revision",
        "none": "unnamed",
        "mixed": "failed",
        "odd": "unverified",
    }
    passing = found.items[0].tests
    assert [(t.revision, t.comparison) for t in passing] == [(head, "current"), (OTHER, "other")]
    assert [(row.ref, row.reason) for row in found.unmatched] == [
        (f"{FEATURE}#nope", "unknown-item")
    ]
    assert found.complete and found.tests_read == 10


def test_without_a_current_revision_nothing_is_current(tmp_path):
    body = suite(case("p", f"{FEATURE}#a1"), revision="a" * 40)
    found = matched(tmp_path, [feature("a1")], body, current=None)
    assert states(found) == {"a1": "unknown-revision"}
    assert found.items[0].tests[0].comparison == "unknown"


@pytest.mark.parametrize(
    ("ref", "reason"),
    [
        ("", "malformed"),
        ("a1", "malformed"),
        (FEATURE, "malformed"),
        (f"{FEATURE}#", "malformed"),
        ("task:netlens/0031#a1", "malformed"),
        ("feature:netlens/0999#a1", "unknown-feature"),
        (f"{FEATURE}#A1", "unknown-item"),
        (f"{FEATURE}#a1 ", "unknown-item"),
    ],
)
def test_a_name_that_matches_no_item_is_listed(tmp_path, ref, reason):
    body = suite(case("t", ref), revision="a" * 40)
    found = matched(tmp_path, [feature("a1")], body)
    assert states(found) == {"a1": "unnamed"}
    assert [row.reason for row in found.unmatched] == [reason]


def test_repeated_ids_read_unverified(tmp_path):
    body = suite(
        case("one", f"{FEATURE}#a1"),
        case("two", f"{FEATURE}#a2"),
        case("three", "feature:netlens/0032#b1"),
        revision="a" * 40,
    )
    twice = [feature("b1", number="0032"), feature("b2", number="0032")]
    found = matched(tmp_path, [feature("a1", "a1", "a2"), *twice], body)
    rows = [(row.feature, row.item, row.state, len(row.tests)) for row in found.items]
    assert rows == [
        ("netlens/0031", "a1", "unverified", 0),
        ("netlens/0031", "a1", "unverified", 0),
        ("netlens/0031", "a2", "passed", 1),
        ("netlens/0032", "b1", "unverified", 0),
        ("netlens/0032", "b2", "unverified", 0),
    ]
    assert [row.reason for row in found.unmatched] == ["repeated-item"] * 2


def test_ids_that_read_the_same_once_exported_are_ambiguous(tmp_path):
    ids = ("x" * 200 + "1", "x" * 200 + "2")
    body = suite(case("t", f"{FEATURE}#{ids[0]}"), revision="a" * 40)
    found = matched(tmp_path, [feature(*ids)], body)
    assert [row.state for row in found.items] == ["unverified"] * 2


def test_suite_level_names_do_not_count(tmp_path):
    body = suite(case("t")).replace(
        '"pytest">',
        f'"pytest"><properties><property name="etat-major.acceptance" value="{FEATURE}#a1"/>'
        "</properties>",
    )
    found = matched(tmp_path, [feature("a1")], body)
    assert states(found) == {"a1": "unnamed"}
    assert [row.reason for row in found.unmatched] == ["not-on-a-test"]


def test_other_projects_are_counted_and_not_named(tmp_path):
    secret = feature("a1", project="secret")
    body = suite(case("t", "feature:secret/0031#a1"), revision="a" * 40)
    found = matched(tmp_path, [feature("a1"), secret], body, project="netlens")
    assert found.other_projects == 1 and "secret" not in repr(found)
    assert matched(tmp_path, [secret], body).items[0].state == "passed"


def test_lists_are_bounded_and_a_cut_never_hides_a_failure(tmp_path):
    cases = [case(f"t{n}", f"{FEATURE}#a0") for n in range(30)]
    cases += [case("zz", f"{FEATURE}#a0", result=FAILURE)]
    cases += [case(f"u{n}", f"{FEATURE}#nope{n}") for n in range(101)]
    ids = [f"a{n}" for n in range(21)]
    found = matched(tmp_path, [feature(*ids)], suite(*cases, revision="a" * 40))
    first = found.items[0]
    assert (first.state, first.tests[0].result) == ("failed", "failed")
    assert (len(first.tests), first.omitted_tests) == (20, 11)
    assert found.omitted == {"acceptance_items": 1, "tests": 11, "unmatched": 1}
    assert not found.complete


def test_output_size_is_bounded(tmp_path, monkeypatch):
    cases = [case("n" * 200 + str(n), f"{FEATURE}#a1", result=FAILURE) for n in range(20)]
    body = suite(*cases, revision="a" * 40)
    monkeypatch.setattr("etat_major.acceptance_tests.MAX_BYTES", 2500)
    found = matched(tmp_path, [feature("a1")], body)
    assert (found.items[0].state, len(found.items[0].tests)) == ("failed", 3)
    monkeypatch.setattr("etat_major.acceptance_tests.MAX_BYTES", 1)
    found = matched(tmp_path, [feature("a1")], body)
    assert found.items == () and found.omitted == {"acceptance_items": 1, "tests": 20}


@pytest.mark.parametrize("name", ["\u8a66" * 250, "\U0001f600" * 300])
def test_unmatched_names_never_push_out_an_item(tmp_path, name):
    cases = [case("bad", f"{FEATURE}#a1", result=FAILURE)]
    cases += [case(f"{n}{name}", f"{FEATURE}#{n}{name}") for n in range(100)]
    found = matched(tmp_path, [feature("a1", "a2")], suite(*cases, revision="a" * 40))
    assert len(json.dumps(asdict(found), indent=2)) <= MAX_BYTES
    assert states(found) == {"a1": "failed", "a2": "unnamed"}
    assert [test.result for test in found.items[0].tests] == ["failed"]
    assert found.omitted == {"unmatched": 90} and not found.complete


def test_too_many_items_drop_those_without_evidence_first(tmp_path):
    ids = [f"{n:02}{'\u8a66' * 60}" for n in range(20)]
    features = [feature(*ids, number=f"{n:04}") for n in range(100)]
    last = f"feature:netlens/0099#{ids[-1]}"
    cases = [case("ok", f"feature:netlens/0098#{ids[0]}"), case("bad", last, result=FAILURE)]
    found = matched(tmp_path, features, suite(*cases, revision="a" * 40))
    size = len(json.dumps(asdict(found), indent=2))
    assert MAX_BYTES - 1000 < size <= MAX_BYTES
    assert [row.state for row in found.items if row.state != "unnamed"] == ["passed", "failed"]
    assert found.items[-1].item == ids[-1]
    assert found.omitted == {"acceptance_items": 2000 - len(found.items), "tests": 2}


@pytest.fixture
def history(tmp_path):
    root = tmp_path / "history"
    root.mkdir()
    return History(root)


@pytest.fixture
def item_history(history: History):
    history.feature(
        "tasks: [task:netlens/0042]\nacceptance:\n"
        "- {id: a1, text: First}\n- {id: a2, text: Second}\n- {id: a3, text: Third}"
    )
    return history


def progress(history, capsys, *extra, output="json", status=0):
    assert main([*history.args(output), *map(str, extra)]) == status
    return capsys.readouterr()


def test_progress_shows_items_and_changes_no_state(item_history, capsys, tmp_path):
    before = json.loads(progress(item_history, capsys).out)["data"]
    junit = write(
        tmp_path / "junit.xml",
        suite(case("p", f"{FEATURE}#a1"), case("f", f"{FEATURE}#a2", result=FAILURE)),
    )
    extra = ("--junit", junit, "--junit-revision", item_history.base.upper())
    envelope = json.loads(progress(item_history, capsys, *extra).out)
    data = dict(envelope["data"])
    found = data.pop("acceptance_tests")
    assert data == before and "acceptance_tests" not in before
    assert data["features"]["netlens/0031"]["accepted"] == "unverified"
    assert [row["state"] for row in found["items"]] == ["passed", "failed", "unnamed"]
    assert found["current_revision"] == item_history.base

    schema = json.loads((SCHEMAS / "progress.schema.json").read_text())
    assert not list(Draft202012Validator(schema).iter_errors(envelope))

    text = progress(item_history, capsys, *extra, output="text").out
    assert (
        f"  feature:netlens/0031#a1  passed\n    passed  at {item_history.base} (current)" in text
    )
    assert "not human acceptance" in text

    item_history.commit("Move on")
    text = progress(item_history, capsys, *extra, output="text").out
    assert "feature:netlens/0031#a1  other-revision" in text
    assert "(current)" not in text


def test_progress_refuses_bad_input_with_exit_2(item_history, capsys, tmp_path):
    bad = tmp_path / "junit.xml"
    bad.write_text("<!DOCTYPE x><testsuites/>")
    error = progress(item_history, capsys, "--junit", bad, output="text", status=2).err
    assert "DOCTYPE" in error and "Traceback" not in error and str(tmp_path) not in error
    alone = ("--junit-revision", item_history.base)
    assert "--junit" in progress(item_history, capsys, *alone, output="text", status=2).err


def test_real_file_reaches_the_page_and_the_export(planning_workspace, client_for, history):
    flags = ("--repo", history.repo, "--junit", REAL)
    with client_for(planning_workspace) as client:
        plain = client.get("/project.json").json()
        assert "acceptance-tests" not in client.get("/").text
    with client_for(planning_workspace, *flags) as client:
        page = client.get("/").text
        data = client.get("/project.json").json()
    assert planning_errors(data) == []
    found = data.pop("acceptance_tests")
    assert {row["state"] for row in found["items"]} == {"other-revision"}
    assert {"label": ACCEPTANCE_TESTS_LABEL, "status": "recorded"} in data["sources"]
    assert "acceptance_tests" not in plain
    for key in ("features", "tasks", "roadmap", "components"):
        assert data[key] == plain[key]
    section = page.split('<section id="acceptance-tests">', 1)[1].split("</section>", 1)[0]
    assert "not the current revision" in section and "Graph updates at least" in section
    assert "(current)" not in section
    assert "no such acceptance item" in section and "is not human acceptance" in section


def test_invalid_file_is_reported_and_does_not_hide_planning(
    planning_workspace, client_for, tmp_path
):
    path = tmp_path / "junit.xml"
    path.symlink_to(REAL)
    with client_for(planning_workspace, "--junit", path) as client:
        page = client.get("/")
        data = client.get("/project.json").json()
    assert page.status_code == 200 and 'id="acceptance-tests"' not in page.text
    assert "acceptance_tests" not in data
    assert {"label": ACCEPTANCE_TESTS_LABEL, "status": "invalid"} in data["sources"]
    assert ("junit.xml", "file") in {(row["path"], row["field"]) for row in data["issues"]}


def test_supplied_revision_does_not_follow_a_replaced_file(
    planning_workspace, client_for, history, tmp_path
):
    junit = write(tmp_path / "junit.xml", suite(case("p", f"{FEATURE}#a1")))
    flags = ("--repo", history.repo, "--junit", junit, "--junit-revision", history.base)

    def state(client):
        return client.get("/project.json").json()["acceptance_tests"]["items"][0]["state"]

    with client_for(planning_workspace, *flags) as client:
        token = client.get("/").text.split("refresh?token=", 1)[1].split('"', 1)[0]
        client.get(f"/refresh?token={token}")
        assert state(client) == "passed"
        write(junit, suite(case("replaced", f"{FEATURE}#a1")))
        client.get(f"/refresh?token={token}")
        assert state(client) == "unknown-revision"
        write(junit, suite(case("stated", f"{FEATURE}#a1"), revision=history.base))
        client.get(f"/refresh?token={token}")
        assert state(client) == "passed"


HOSTILE = '<script>alert(1)</script>"\u202e\u001b' + "/home/someone/secret"


def test_hostile_text_is_escaped_everywhere(planning_workspace, history, tmp_path, capsys):
    from etat_major.planning_html import render

    record = next((planning_workspace / "features" / "netlens").glob("*.md"))
    text = record.read_text()
    item = json.dumps("<img src=x onerror=alert(1)>\u202e")
    text = text.replace("- id: a1", f"- id: {item}", 1)
    authored = "text: Graph updates at least once per second."
    assert authored in text
    hostile = json.dumps("<svg onload=alert(2)>\u202e /home/someone/secret")
    record.write_text(text.replace(authored, f"text: {hostile}", 1))
    name = HOSTILE.replace("\u001b", "")  # XML cannot carry the escape character
    junit = write(
        tmp_path / "junit.xml",
        suite(
            case(name, f"{FEATURE}#<img src=x onerror=alert(1)>\u202e", f"{FEATURE}#{name}"),
            revision=history.base,
        ),
    )
    inputs = PlanningInputs(planning_workspace, "netlens", repo=history.repo, junit=junit)
    page = render(load_planning_view(inputs))
    assert "<script>alert" not in page and "<img" not in page
    assert "\u202e" not in page and "someone" not in page
    assert "&lt;img src=x onerror=alert(1)&gt;\\u202e" in page
    section = page.split('<section id="acceptance-tests">', 1)[1].split("</section>", 1)[0]
    assert "&lt;svg onload=alert(2)&gt;" in section and "<svg onload" not in page
    args = ["--workspace", str(planning_workspace), "--project", "netlens"]
    extra = ["--repo", str(history.repo), "--junit", str(junit)]
    assert main(["export", "planning", "--json", *args, *extra]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["acceptance_tests"]["items"][0]["state"] == "passed"
    assert planning_errors(payload) == []
    assert "\u202e" not in json.dumps(payload, ensure_ascii=False)
    history.workspace = planning_workspace
    out = progress(history, capsys, "--junit", junit, output="text").out
    assert "\u202e" not in out and "\u001b" not in out and "someone" not in out


@pytest.mark.parametrize("width", [360, 1280])
def test_long_names_do_not_scroll_the_page_sideways(planning_workspace, tmp_path, width):
    from etat_major.web import create_app

    names = [case("n" * 240, f"{FEATURE}#a1"), case("m" * 240, f"{FEATURE}#{'z' * 240}")]
    junit = write(tmp_path / "junit.xml", suite(*names, revision=OTHER))
    view = load_planning_view(PlanningInputs(planning_workspace, "netlens", junit=junit))
    with launched(tmp_path / "browser") as browser, serving(create_app(view)) as origin:
        tab = Tab(browser, width)
        tab.open(origin + "/")
        assert tab.wait("document.querySelector('#acceptance-tests')?.innerText.length") > 400
        assert tab.run("document.documentElement.scrollWidth <= innerWidth")
        assert tab.problems() == []
