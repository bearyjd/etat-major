"""Credentials and hosts in a plan never reach a record or the printed output.

Every secret and host here is made up.
"""

import time

import pytest

from etat_major.plan_private import shown_text
from etat_major.plan_source import refusal, storable_path
from plan_support import CHANGE, PEOPLE, SPEC

REFUSED = "the redaction check found an address, absolute path or credential"
LABELS = ("api-key", "client-secret", "access-key", "x-api-key", "password")
HOST_CODE = ("cc", "java", "md", "py", "rs", "sh", "tf")
MADE_UP = "hunter2abc"
LINES = [
    "api-key: hunter2abc",
    "client-secret = hunter2abc",
    "access-key=hunter2abc",
    "x-api-key: hunter2abc",
    "call hunter2abc.corp.example.sh",
]


@pytest.mark.parametrize("label", LABELS)
@pytest.mark.parametrize(
    "shape",
    [
        "{}: v1x",
        "{} = v1x",
        "{}=v1x",
        "{}:v1x",
        "set {} : v1x now",
        "the {} is v1x",
        "the {} IS v1x",
        '"{}": "v1x"',
        "'{}' = 'v1x'",
        "\u201c{}\u201d: v1x",
        "`{}`: v1x",
        "`{}: v1x`",
        "**{}**: v1x",
        "**{}:** v1x",
        "*{}* = v1x",
        "_{}_: v1x",
        "__{}__: v1x",
        "***{}***: v1x",
        "~~{}~~: v1x",
        "<b>{}</b>: v1x",
        "{}-prod: v1x",
        "{}s: v1x",
        "{}\uff1a v1x",
        "src/{}: v1x",
    ],
)
def test_labelled_values_are_refused(label, shape):
    underscored, spaced = label.replace("-", "_"), label.replace("-", " ")
    emphasised = label.replace("-", "-**", 1) + ("**" if "-" in label else "")
    names = (label, underscored, spaced, emphasised, label.replace("-", r"\_"))
    names += (label.replace("-", "\u2011"), label.replace("-", ""), f"MY_{underscored}")
    for name in names:
        for cased in (name, name.upper(), name.title()):
            assert refusal(shape.format(cased)) == REFUSED, shape.format(cased)


@pytest.mark.parametrize("ending", [*HOST_CODE, "com"])
@pytest.mark.parametrize(
    "shape",
    [
        "{}",
        "call {} now",
        "see {}.",
        "`{}`",
        "**{}**",
        "_{}_",
        "__{}__",
        '"{}"',
        "({})",
        "{}:8080",
        "{}/pages/setup.html",
        "docs/{}/setup.md",
        "docs/{}",
        "*.{}",
        ".{}",
        "--{}",
        "server={}",
    ],
)
def test_dotted_hosts_are_refused(ending, shape):
    for host in (f"build01.corp.example.{ending}", f"build.example.{ending}"):
        for cased in (host, host.upper()):
            assert refusal(shape.format(cased)) == REFUSED, shape.format(cased)


@pytest.mark.parametrize(
    "text",
    [
        "**build01**.corp.example.sh",
        r"build01\.corp\.example\.sh",
        "inventory/build01.corp.example.com.yml",
        "bearer abc-def-ghi",
        "ssh build01.sh",
        "host: build01.sh",
        "token.sh = hunter2abc",
        "src/token.md: password: hunter2abc",
        "Read keys/sk-ant-abcdefgh.py",
        "Read keys/A1b2C3d4E5f6G7h8I9j0K1l2M3n4.json",
    ],
)
def test_other_private_text_is_refused(text):
    assert refusal(text) == REFUSED


@pytest.mark.parametrize(
    "text",
    [
        "src/app.py",
        "tasks.md",
        ".github/workflows/ci.yml",
        "docs/a-b/c.md",
        "Keep it read-only from end-to-end",
        "Edit `src/app.py`, **tasks.md** and _docs/a-b/c.md_",
        "`app.py`'s imports",
        "src/app.py:42 loops",
        "src/auth/token.py: refresh earlier",
        "docs/api-key.md is out of date",
        "tokenizer: split words",
        "TokenService: refresh earlier",
        "Add a reset-password form",
        "Copy .env.example to .env.production.local",
        "src/__init__.py and *.test.ts",
        "App.test.tsx, vite.config.js and node.js",
        "src/shared/components/OAuth2CallbackHandlerTest.tsx",
        "locales/sk-SK.json",
        "Deploy with build01.sh",  # a host that looks exactly like a file name
    ],
)
def test_ordinary_plan_text_is_kept(text):
    assert refusal(text) is None


def _absent(out, err):
    assert MADE_UP not in out + err


@pytest.mark.parametrize("line", LINES)
def test_spec_kit_text_never_reaches_the_patch_or_the_list(plan_run, spec_kit, line):
    (spec_kit / SPEC / "spec.md").write_text(
        f"# Feature Specification: {line}\n\n**Input**: {line}\n**{line}**: x\n\n"
        f"## {line}\n\ntext\n\n## Requirements\n\n### {line}\n\n- **FR-001**: a\n"
        f"- **FR-002**: {line}\n\n### User Story 1\n\n- **Given** {line}\n"
    )
    (spec_kit / SPEC / "tasks.md").write_text(
        f"# {line}\n\n## {line}\n\n- [ ] T1 a\n- [ ] T2 {line}\n"
    )
    patch, err = plan_run(spec_kit, *PEOPLE)
    _absent(patch, err)
    assert "FR-001" in patch and "T1 a" in patch and "001-scan-history: Tasks" in patch
    assert f'{SPEC}/spec.md:6: "(withheld)": 1 block' in err
    assert f"FR-002: {REFUSED}" in err and f"task item: {REFUSED}" in err
    _absent(*plan_run(spec_kit))  # without people, each task title is listed


@pytest.mark.parametrize("line", LINES)
def test_openspec_text_never_reaches_the_patch_or_the_list(plan_run, openspec, line):
    (openspec / CHANGE / "proposal.md").write_text(
        f"# Change: {line}\n\n## Why\n\nPeople ask.\n\n{line}\n\n## What Changes\n\n- {line}\n"
    )
    (openspec / CHANGE / "specs" / "scan-export" / "spec.md").write_text(
        f"## ADDED Requirements\n\n### Requirement: {line}\n\nOne.\n\n#### {line}\n\ntext\n"
    )
    patch, err = plan_run(openspec, *PEOPLE)
    _absent(patch, err)
    assert "problem: People ask." in patch and f"text: {REFUSED}" in err


@pytest.mark.parametrize("label", ["api-key:", "**API key:**", "`client_secret` =", "Password is"])
def test_a_value_in_the_next_paragraph_is_refused(plan_run, openspec, label):
    (openspec / CHANGE / "proposal.md").write_text(
        f"## Why\n\nPeople ask.\n\n{label}\n\n{MADE_UP}\n\nThey still do.\n"
    )
    patch, err = plan_run(openspec)
    _absent(patch, err)
    assert "They still do." in patch and "text: it is or follows a credential label" in err


@pytest.mark.parametrize("name", ["hunter2abc.corp.example.sh", "hunter2abc.example.com"])
def test_a_folder_named_after_a_host_is_listed_without_its_name(plan_run, spec_kit, openspec, name):
    (spec_kit / SPEC).rename(spec_kit / "specs" / name)
    (openspec / CHANGE / "specs" / "scan-export").rename(openspec / CHANGE / "specs" / name)
    err = plan_run(spec_kit, status=2)[1]
    _absent("", err)
    assert "specs/(withheld): the name has characters a source path cannot keep, or" in err
    patch, err = plan_run(openspec)
    _absent(patch, err)
    assert f"{CHANGE}/specs/(withheld)/spec.md: the name has" in err


@pytest.mark.parametrize("name", [line.replace("call ", "") for line in LINES])
def test_private_file_names_are_not_printed(plan_run, spec_kit, name):
    (spec_kit / SPEC / name).write_text("x")
    patch, err = plan_run(spec_kit)
    _absent(patch, err)
    assert f"{SPEC}/(withheld): file with no matching record" in err
    (spec_kit / SPEC / name).unlink()
    (spec_kit / SPEC / name).symlink_to("spec.md")
    err = plan_run(spec_kit, status=2)[1]
    _absent("", err)
    assert "not a link" in err
    _absent("", plan_run(spec_kit, "--only", name, status=2)[1])


def test_a_folder_named_after_a_credential_word_keeps_its_tasks(plan_run, spec_kit):
    folder = (spec_kit / SPEC).rename(spec_kit / "specs" / "add-api-key")
    (folder / "tasks.md").write_text("## Phase 1\n\n- [ ] T1 a\n")
    assert "title: Tasks for add-api-key, group 1\n" in plan_run(spec_kit, *PEOPLE)[0]
    folder = folder.rename(spec_kit / "specs" / "client-secret")
    (folder / "tasks.md").write_text(f"## {MADE_UP}\n\n- [ ] T1 a\n")
    patch, err = plan_run(spec_kit, *PEOPLE)
    assert MADE_UP not in patch and "group title: the redaction check" in err


def test_long_ordinary_folder_names_can_be_stored():
    assert storable_path("specs/001-Keep_history-of-every-single-scan/spec.md")
    assert storable_path("specs/split-tasks.py/spec.md")


def test_a_long_heading_is_cut_before_it_is_checked():
    assert shown_text("a " * 600 + "api-key: hunter2abc", limit=2000).count("a ") == 500


HOSTILE = [
    "a.",
    "a-",
    "_",
    "a/",
    "api-key",
    "password_",
    "token.",
    "x-client-",
    "\u2011a.py ",
    "A1b2",
    "*`",
    "<b",
    "a.py ",
    "sk-a/",
    "a" * 500_000 + ".",
]


@pytest.mark.parametrize("unit", HOSTILE, ids=range(len(HOSTILE)))
def test_hostile_text_is_checked_quickly(unit):
    # Typical time is under 20 ms per field; exponential backtracking would never finish.
    text = (unit * 1000)[:999] + "!"
    start = time.process_time()
    refusal(text)
    shown_text(unit * 1000, limit=120)
    assert time.process_time() - start < 5


@pytest.mark.parametrize("unit", ["token_", "token-", "token.", "token.py: ", "api ", "a.py "])
@pytest.mark.parametrize("ending", [" ! x:", " api-key:"])
def test_a_paragraph_as_long_as_a_file_is_checked_quickly(plan_run, openspec, unit, ending):
    # The label check runs before the length limit. Quadratic time would take a minute here.
    long = (unit * 50_000)[:250_000] + ending
    (openspec / CHANGE / "proposal.md").write_text(f"## Why\n\nPeople ask.\n\n{long}\n\nEnd.\n")
    start = time.process_time()
    patch, _ = plan_run(openspec)
    assert time.process_time() - start < 5
    assert "People ask." in patch and "token" not in patch


def test_a_very_long_label_still_covers_the_next_paragraph(plan_run, openspec):
    label = "token_" + "a" * 5000
    (openspec / CHANGE / "proposal.md").write_text(
        f"## Why\n\nPeople ask.\n\n{label}:\n\n{MADE_UP}\n"
    )
    patch, err = plan_run(openspec)
    _absent(patch, err)
    assert "People ask." in patch
