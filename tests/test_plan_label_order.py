"""A label left out of a field, or put in a heading inside a list, still guards its value.

Every secret here is made up.
"""

import time

import pytest

from plan_support import CHANGE, PEOPLE, SPEC

SPLIT = "it is or follows a credential label"
MADE_UP = "hunter2abc"


def _proposal(plan_run, folder, heading, body):
    """Import a proposal with ordinary text around ``body``, and return the patch and list."""
    text = f"## {heading}\n\nPeople ask.\n\n{body}\n\nLast words.\n"
    (folder / CHANGE / "proposal.md").write_text(text)
    patch, err = plan_run(folder)
    assert MADE_UP not in patch + err
    assert "People ask." in patch
    return patch, err


@pytest.mark.parametrize("heading", ["Why", "What Changes"])
@pytest.mark.parametrize("value", ["= {}", ": {}", "is {}"])
@pytest.mark.parametrize(
    "before",
    [
        "- [ ] Rotate these tokens:\n- db password\n- ",
        "- [ ] Rotate these tokens:\n\ndb password\n\n",
        "- Rotate\n  - [ ] Set token:\n  - db password\n- ",
        "- [ ] Rotate these tokens:\n- `api-key`\n- note\n- ",
        "Set clientKey:\n\ndb password\n\n",
        "- Set clientKey:\n  - db password\n- ",
        "clientKey: x, db password\n\n",
    ],
)
def test_a_refused_label_without_a_separator_still_guards_its_value(
    plan_run, openspec, heading, value, before
):
    # The label is left out because it follows another one, so the field does not show it.
    patch, err = _proposal(plan_run, openspec, heading, before + value.format(MADE_UP))
    assert "Last words." in patch
    assert f'"{heading}": text: {SPLIT}' in err


@pytest.mark.parametrize(
    "blocks",
    [
        ("- [ ] Rotate these tokens:", "- db password", "- is"),
        ("- [ ] Rotate these tokens:", "- db password", "- ="),
        ("- db password", "- [ ] Rotate these tokens:", "- is"),
    ],
)
def test_a_separator_alone_after_a_refused_label_still_guards_the_value(plan_run, openspec, blocks):
    _proposal(plan_run, openspec, "Why", "\n".join([*blocks, f"- {MADE_UP}"]))


def test_ordinary_text_after_a_refused_label_is_kept(plan_run, openspec):
    body = "- [ ] Rotate these tokens:\n- db password\n- Ship it: today"
    patch, _ = _proposal(plan_run, openspec, "Why", body)
    assert "Ship it: today" in patch and "Last words." in patch


@pytest.mark.parametrize(
    "text",
    [
        "## P\n\n- [ ] a\n\n  ### Set api-key:\n\n  - [ ] {}\n",
        "## P\n\n- Set api-key:\n\n  ## {}\n\n  more\n\n  - [ ] t\n\n- [ ] u\n\n## Z\n\n- [ ] v\n",
    ],
)
def test_a_heading_inside_a_list_item_is_read_in_source_order(plan_run, spec_kit, text):
    path = f"{SPEC}/tasks.md"
    (spec_kit / path).write_text(text.format(MADE_UP) + "\n## Y\n\n- [ ] T9 b\n")
    patch, err = plan_run(spec_kit, *PEOPLE)
    assert MADE_UP not in patch + err
    assert "T9 b" in patch and SPLIT in err


@pytest.mark.parametrize("between", ["", "- [ ] foo\n  "])
def test_a_heading_inside_an_item_of_a_text_field_guards_the_next_item(plan_run, openspec, between):
    body = f"- a\n\n  ### Set api-key:\n\n  {between}- {MADE_UP}"
    _, err = _proposal(plan_run, openspec, "Why", body)
    assert f'"Why": text: {SPLIT}' in err


def test_many_refused_labels_are_checked_quickly(plan_run, openspec):
    body = "- [ ] api-key:\n- db password\n" * 7_000
    start = time.process_time()
    _proposal(plan_run, openspec, "Why", body + f"- = {MADE_UP}")
    assert time.process_time() - start < 40


@pytest.mark.parametrize(
    "label", ['Set "api-key:"', "(api-key:)", "[api-key:](x.md)", "api-key: <!-- x -->", "API key"]
)
def test_the_contract_names_split_labels_that_are_still_kept(plan_run, spec_kit, label):
    # Not wanted, but documented in docs/contracts/plan-import.md. Keep the two in step.
    (spec_kit / SPEC / "tasks.md").write_text(f"## P\n\n- [ ] {label}\n- [ ] {MADE_UP}\n")
    patch, _ = plan_run(spec_kit, *PEOPLE)
    assert f"+- {MADE_UP}" in patch
