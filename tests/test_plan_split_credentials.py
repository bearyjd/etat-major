"""A credential label and its value never meet in a record, wherever the source splits them.

Every secret here is made up.
"""

import re
import time
from pathlib import Path

import pytest

from etat_major.plan_source import refusal
from plan_support import CHANGE, PEOPLE, SPEC, applied, fields

REFUSED = "the redaction check found an address, absolute path or credential"
SPLIT = "it is or follows a credential label"
MADE_UP = "hunter2abc"
ENDINGS = ["api-key:", "**API key:**", "`client_secret` =", "The password is", "clientKey:"]


def _tasks(folder, name, text):
    """Rename the Spec Kit feature folder and write its task file."""
    moved = (folder / SPEC).rename(folder / "specs" / name)
    (moved / "tasks.md").write_text(text)
    return f"specs/{name}/tasks.md"


def _titles(patch):
    """Return the titles of the task records, as YAML reads them."""
    parts = [part for part in patch.split("diff --git ") if part.startswith("a/tasks/")]
    lines = [[line[1:] for line in part.splitlines() if line.startswith("+")] for part in parts]
    return [fields("\n".join(body[1:]) + "\n")["title"] for body in lines]


def _absent(out, err):
    assert MADE_UP not in out + err


@pytest.mark.parametrize(
    "name",
    ["db_password", "prod_token", "staging-api-key", "api-key", "secretKey", "my-clientKey"]
    + ["001-rotate-every-staging-and-production-api-key", "db-host"],
)
def test_a_folder_and_a_heading_never_join_into_a_credential(plan_run, spec_kit, name):
    rel = _tasks(spec_kit, name, f"## {MADE_UP}\n\n- [ ] T1 a\n\n## Phase 2\n\n- [ ] T2 b\n")
    patch, err = plan_run(spec_kit, *PEOPLE)
    _absent(patch, err)
    assert f"{rel}:1: group title: {REFUSED}" in err
    titles = _titles(patch)
    assert len(set(titles)) == 2 and all(refusal(title) is None for title in titles)
    _absent(*plan_run(spec_kit))  # without people, each task title is listed


def test_a_folder_that_reads_as_a_host_and_a_label_is_not_imported(plan_run, spec_kit):
    _tasks(spec_kit, "db.password", f"## {MADE_UP}\n\n- [ ] T1 a\n")
    _absent("", plan_run(spec_kit, *PEOPLE, status=2)[1])


def test_a_refused_heading_without_items_kept_is_not_printed(plan_run, spec_kit):
    rel = _tasks(spec_kit, "db_password", f"## {MADE_UP}\n\n- [ ]\n\nmore\n")
    patch, err = plan_run(spec_kit, *PEOPLE)
    _absent(patch, err)
    assert f'{rel}:1: "(withheld)": 1 block' in err


@pytest.mark.parametrize(
    ("name", "titles"),
    [
        ("add-api-key", ["Tasks for add-api-key, group 1", "Tasks for add-api-key, group 2"]),
        ("add-login", ["add-login: Phase 1", "add-login: Phase 2"]),
        (
            "001-user-authentication-and-login-flow",
            [f"001 user authentication and login flow: Phase {n}" for n in (1, 2)],
        ),
    ],
)
def test_ordinary_folders_get_a_usable_title(plan_run, spec_kit, name, titles):
    _tasks(spec_kit, name, "## Phase 1\n\n- [ ] T1 a\n\n## Phase 2\n\n- [ ] T2 b\n")
    patch, _ = plan_run(spec_kit, *PEOPLE)
    assert _titles(patch) == titles
    assert "T1 a" in patch and "T2 b" in patch


def test_a_split_group_and_a_group_without_a_heading_keep_a_safe_title(plan_run, spec_kit):
    items = "".join(f"- [ ] T{n} a\n" for n in range(21))
    rel = _tasks(spec_kit, "add-api-key", items)
    patch, err = plan_run(spec_kit, *PEOPLE)
    assert _titles(patch) == [f"Tasks for add-api-key, group 1 ({n} of 2)" for n in (1, 2)]
    assert f"{rel}:1: group title" not in err  # no heading was lost


@pytest.mark.parametrize("ending", ENDINGS)
def test_a_value_in_the_next_task_item_is_refused(plan_run, spec_kit, ending):
    path = f"{SPEC}/tasks.md"
    (spec_kit / path).write_text(
        f"## Phase 1\n\n- [ ] T1 a\n- [ ] Set {ending}\n- [ ] {MADE_UP}\n- [ ] T4 b\n"
    )
    patch, err = plan_run(spec_kit, *PEOPLE)
    _absent(patch, err)
    assert "T1 a" in patch and "T4 b" in patch and ending not in patch
    assert f"{path}:4: task item: {SPLIT}" in err and f"{path}:5: task item: {SPLIT}" in err


@pytest.mark.parametrize("ending", ENDINGS)
@pytest.mark.parametrize(
    "before",
    ["## Set {}\n\n", "## Phase 1\n\nSet {}\n\n", "## P\n\n- Set {}\n", "## P\n\n- a\n  - {}\n"],
)
def test_a_value_after_a_heading_or_plain_text_is_refused(plan_run, spec_kit, before, ending):
    (spec_kit / SPEC / "tasks.md").write_text(
        f"{before.format(ending)}- [ ] {MADE_UP}\n- [ ] T2 b\n"
    )
    patch, err = plan_run(spec_kit, *PEOPLE)
    _absent(patch, err)
    assert "T2 b" in patch and f"task item: {SPLIT}" in err
    assert all(ending not in title for title in _titles(patch))


@pytest.mark.parametrize("ending", ENDINGS)
def test_a_heading_after_a_label_is_refused(plan_run, spec_kit, ending):
    (spec_kit / SPEC / "tasks.md").write_text(
        f"## Phase 1\n\n- [ ] T1 a\n- [ ] Set {ending}\n\n## {MADE_UP}\n\n- [ ] T3 b\n"
        f"\nSet {ending}\n\n## {MADE_UP}\n\ntext\n"
    )
    patch, err = plan_run(spec_kit, *PEOPLE)
    _absent(patch, err)
    assert _titles(patch) == ["001-scan-history: Phase 1", "001-scan-history: Tasks"]
    assert f"group title: {SPLIT}" in err and '"(withheld)": 1 block' in err


@pytest.mark.parametrize("ending", ENDINGS)
def test_a_value_in_the_next_requirement_is_refused(plan_run, spec_kit, openspec, ending):
    (spec_kit / SPEC / "spec.md").write_text(
        f"# T\n\n## Requirements\n\n- **FR-001**: a\n- **FR-002**: Set {ending}\n"
        f"- **FR-003**: {MADE_UP}\n\n### User Story 1\n\n- **Given** {ending}\n"
        f"- **Given** {MADE_UP}\n- **Given** b\n"
    )
    patch, err = plan_run(spec_kit)
    _absent(patch, err)
    assert "FR-001" in patch and "US1-3" in patch
    assert all(f"{item}: {SPLIT}" in err for item in ("FR-002", "FR-003", "US1-1", "US1-2"))
    (openspec / CHANGE / "specs" / "scan-export" / "spec.md").write_text(
        "## ADDED Requirements\n\n### Requirement: One\n\na\n\n"
        f"### Requirement: Two\n\nSet {ending}\n\n### Requirement: {MADE_UP}\n\nb\n"
    )
    patch, err = plan_run(openspec)
    _absent(patch, err)
    assert "One: a" in patch and f"R2: {SPLIT}" in err and f"R3: {SPLIT}" in err


def test_a_value_after_a_label_is_refused_in_titles_and_other_sections(
    plan_run, spec_kit, openspec
):
    (spec_kit / SPEC / "spec.md").write_text(
        f"api-key:\n\n# {MADE_UP}\n\n**Input**: x\n\n## Requirements\n\n- **FR-001**: a\n"
    )
    _absent(*plan_run(spec_kit))
    (spec_kit / SPEC / "spec.md").write_text(
        f"# api-key:\n\n**Input**: {MADE_UP}\n\n## Requirements\n\n- **FR-001**: a\n"
    )
    _absent(*plan_run(spec_kit))
    (openspec / CHANGE / "proposal.md").write_text(
        f"## Why\n\nPeople ask.\n\n- [ ] api-key:\n\n{MADE_UP}\n\n## What Changes\n\n- b\n"
    )
    _absent(*plan_run(openspec))


@pytest.mark.parametrize("ending", ENDINGS)
def test_a_value_in_a_joined_sub_item_is_refused(plan_run, spec_kit, openspec, ending):
    # The label is a checkbox sub-item, which stands alone. The value is joined to the parent.
    nested = f"\n  - [ ] Set {ending}\n  - {MADE_UP}\n"
    (spec_kit / SPEC / "tasks.md").write_text(f"## P\n\n- [ ] Configure{nested}- [ ] T2 b\n")
    (spec_kit / SPEC / "spec.md").write_text(
        f"# T\n\n## Requirements\n\n- **FR-001**: a{nested}- **FR-002**: b\n\n"
        f"### User Story 1\n\n- **Given** a{nested}- **Given** b\n"
    )
    patch, err = plan_run(spec_kit, *PEOPLE)
    _absent(patch, err)
    assert all(kept in patch for kept in ("T2 b", "FR-002", "US1-2"))
    assert f"tasks.md:3: task item: {SPLIT}" in err and f"tasks.md:4: task item: {SPLIT}" in err
    assert f"FR-001: {SPLIT}" in err and f"US1-1: {SPLIT}" in err
    (openspec / CHANGE / "proposal.md").write_text(
        f"## Why\n\nPeople ask.\n\n- a{nested}\n## What Changes\n\n- b\n"
    )
    (openspec / CHANGE / "specs" / "scan-export" / "spec.md").write_text(
        f"## ADDED Requirements\n\n### Requirement: One\n\n- a{nested}\n### Requirement: Two\n\nb\n"
    )
    patch, err = plan_run(openspec)
    _absent(patch, err)
    assert "People ask." in patch and "Two: b" in patch
    assert f'"Why": text: {SPLIT}' in err and f"R1: {SPLIT}" in err


@pytest.mark.parametrize("heading", ["Why", "What Changes"])
@pytest.mark.parametrize(
    "between",
    ["\n- [ ] foo\n\n", "  - [ ] foo\n- ", "- [x] done\n- ", "- [ ] foo\n- [ ] bar\n-\n- "]
    + ["- [ ] foo\n- a\n  - "],
)
def test_a_checkbox_item_that_the_field_skips_does_not_end_a_label(
    plan_run, openspec, heading, between
):
    # The item is not part of the field, so the label and the value would be neighbours there.
    label = "Set api-key:" if between.startswith("\n") else "- Set api-key:"
    path = f"{CHANGE}/proposal.md"
    (openspec / path).write_text(
        f"## {heading}\n\nPeople ask.\n\n{label}\n{between}{MADE_UP}\n\n### More\n\nb\n"
    )
    patch, err = plan_run(openspec)
    _absent(patch, err)
    assert "People ask." in patch
    assert err.count(f'"{heading}": text: {SPLIT}') >= 2  # the label, the value, an empty item


@pytest.mark.parametrize("heading", ["Why", "What Changes"])
@pytest.mark.parametrize(
    "between",
    [
        "- [ ] {}\n- [ ] foo\n\n",
        "- [ ] {}\n- [x] done\n- ",
        "- [ ] {}\n  - note\n- ",
        "- [ ] foo\n  - {}\n  - [ ] bar\n- ",
        "- [ ] foo\n\n  {}\n- [ ] bar\n\n",
        "- a\n  - [ ] {}\n  - [ ] foo\n- ",
        "- a\n  - [ ] {}\n  - [ ] foo\n  - ",
        "- a\n  - [ ] {}\n    - note\n  - ",
        "- {}\n  - [ ] foo\n- [ ] bar\n- ",
        "- [ ] {}\n- [ ] foo\n-\n- ",
    ],
)
def test_a_label_in_a_skipped_checkbox_item_reaches_the_next_text_kept(
    plan_run, openspec, heading, between
):
    # The field leaves out the label and what stands after it, so only the value would be stored.
    (openspec / CHANGE / "proposal.md").write_text(
        f"## {heading}\n\nPeople ask.\n\n{between.format('Set api-key:')}{MADE_UP}\n\nLast words.\n"
    )
    patch, err = plan_run(openspec)
    _absent(patch, err)
    assert "People ask." in patch and "Last words." in patch
    assert f'"{heading}": text: {SPLIT}' in err


@pytest.mark.parametrize("empty", ["-", "- [ ]", "- [x]", "- [ ] ", "-\n  - [ ]", "##"])
def test_an_empty_item_does_not_end_a_label(plan_run, spec_kit, empty):
    (spec_kit / SPEC / "tasks.md").write_text(
        f"## P\n\n- [ ] T1 a\n- [ ] Set api-key:\n{empty}\n- [ ] {MADE_UP}\n- [ ] T4 b\n"
    )
    patch, err = plan_run(spec_kit, *PEOPLE)
    _absent(patch, err)
    assert "T1 a" in patch and "T4 b" in patch


def test_an_empty_sub_item_after_a_label_does_not_cost_its_parent(plan_run, spec_kit):
    (spec_kit / SPEC / "tasks.md").write_text(
        "## P\n\n- [ ] T1 a\n  - [ ] Set api-key:\n  -\n\n- [ ] T2 b\n- [ ] T3 c\n"
    )
    patch, _ = plan_run(spec_kit, *PEOPLE)
    assert "T1 a" in patch and "T2 b" not in patch and "T3 c" in patch


@pytest.mark.parametrize("gap", ["\n", "\n\n"])
def test_a_labelled_header_line_after_a_label_is_refused(plan_run, spec_kit, gap):
    end = "\n\n## Requirements\n\n- **FR-001**: a\n"
    path = spec_kit / SPEC / "spec.md"
    path.write_text(f"# T\n\n**API key**:{gap}**{MADE_UP}**: x{end}")
    patch, err = plan_run(spec_kit)
    _absent(patch, err)
    assert '"(withheld)": no matching field' in err
    path.write_text(f"# T\n\n**API key**:{gap}**Input**: {MADE_UP}{end}")
    patch, err = plan_run(spec_kit)
    _absent(patch, err)
    assert f'"(withheld)": {SPLIT}' in err


@pytest.mark.parametrize("name", ["secretKey", "clientKey", "signingKey", "encryptionKey"])
@pytest.mark.parametrize("shape", ["{}: v1x", "{}=v1x", '"{}": "v1x"', "**{}**: v1x", "my.{}: v1x"])
def test_camel_case_and_spaced_key_labels_are_refused(name, shape):
    spaced = re.sub(r"(?=Key)", " ", name)
    for label in (name, name[0].upper() + name[1:], spaced, spaced.replace(" ", "-"), f"{name}s"):
        assert refusal(shape.format(label)) == REFUSED, shape.format(label)


@pytest.mark.parametrize(
    "text",
    ["src/clientKey.ts: rename it", "Rotate the clientKey", "clientKeyboard: x", "primaryKey: id"],
)
def test_ordinary_text_about_keys_is_kept(text):
    assert refusal(text) is None


def test_a_key_inside_a_file_name_is_refused():
    # The key format is short enough that only its own length check refuses it.
    assert refusal("Read keys/sk-abcdefgh.py") == REFUSED
    assert refusal("Read locales/sk-SK.json") is None


@pytest.mark.parametrize("text", ["Use ghp_ab12 here", "Clone build01:apps/history.git"])
def test_short_tokens_and_remotes_are_refused(text):
    # Only the shared redaction rules know these two shapes.
    assert refusal(text) == REFUSED


@pytest.mark.parametrize("kind", ["spec_kit", "openspec"])
def test_the_fixtures_give_the_same_task_titles(plan_run, workspace_dir, request, kind):
    folder: Path = request.getfixturevalue(kind)
    new, err = applied(plan_run, workspace_dir, folder, *PEOPLE)
    titles = [fields(text)["title"] for name, text in new.items() if name.startswith("tasks/")]
    prefix = {"spec_kit": "001-scan-history: ", "openspec": "add-scan-export: "}[kind]
    assert titles and all(title.startswith(prefix) for title in titles)
    assert "group title" not in err and SPLIT not in err


@pytest.mark.parametrize(
    "unit", ["token_", "client ", "secret-", "a/", "token.py: ", "client-key "]
)
@pytest.mark.parametrize("before", ["## ", "- [ ] ", "- "])
def test_long_items_and_headings_are_checked_quickly(plan_run, spec_kit, unit, before):
    long = (unit * 125_000)[:250_000]
    (spec_kit / SPEC / "tasks.md").write_text(f"{before}{long} ! x:\n\n- [ ] T1 a\n")
    start = time.process_time()
    patch, _ = plan_run(spec_kit, *PEOPLE)
    assert time.process_time() - start < 5
    assert "T1 a" in patch


def test_many_skipped_labels_are_checked_quickly(plan_run, openspec):
    boxes = "- [ ] api-key:\n" * 15_000
    (openspec / CHANGE / "proposal.md").write_text(f"## Why\n\nPeople ask.\n\n{boxes}- x\n- b\n")
    start = time.process_time()
    patch, _ = plan_run(openspec)
    assert time.process_time() - start < 20
    assert "People ask. b" in patch


def test_many_labels_are_checked_quickly(plan_run, spec_kit):
    (spec_kit / SPEC / "tasks.md").write_text("- [ ] api-key:\n" * 17_000 + "- [ ] x\n- [ ] T1 a\n")
    start = time.process_time()
    patch, _ = plan_run(spec_kit, *PEOPLE)
    assert time.process_time() - start < 20
    assert "T1 a" in patch


@pytest.mark.parametrize(
    "text",
    [
        MADE_UP,
        "A1b2C3d4E5f6G7h8I9j0K1l2M3n4",
        "correct-horse-battery-staple-correct-horse-battery",
        f"src/{'deadbeef' * 5}.py",
        *(f"{label}: {MADE_UP}" for label in ("key", "MY_KEY", "DB_PASS", "pin", "masterKey")),
        *(f"{label}: {MADE_UP}" for label in ("sshKey", "session cookie", "passwordHash")),
        f"Authorization: Basic {MADE_UP}",
        f"secretValue={MADE_UP}",
        *(f"api-key {MADE_UP}", f"api-key -> {MADE_UP}", f"password ({MADE_UP})"),
        *(f"password was {MADE_UP}", f"password[prod]: {MADE_UP}"),
        *(f"password for prod: {MADE_UP}", f"{MADE_UP} is the password"),
        f"password.txt: {MADE_UP}",
        "example.com.yml",
    ],
)
def test_the_contract_names_what_is_still_kept(text):
    # Not wanted, but documented in docs/contracts/plan-import.md. Keep the two in step.
    assert refusal(text) is None
