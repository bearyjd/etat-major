"""Line up task checklists, which have no item IDs."""

import pytest

from closeout_support import TASK, approved_history, closeout, edit, line, record
from etat_major import closeout as closeout_module


def test_checklists_without_ids_line_up_around_an_inserted_item():
    assert closeout_module._paired(("a", "b"), ("new", "a", "b")) == [
        (None, "new"),
        ("a", "a"),
        ("b", "b"),
    ]


@pytest.mark.parametrize(
    ("old", "new", "rows"),
    [
        ("ab", "", [("a", None), ("b", None)]),
        ("ab", "axb", [("a", "a"), (None, "x"), ("b", "b")]),
        ("axb", "ab", [("a", "a"), ("x", None), ("b", "b")]),
        ("axb", "ayb", [("a", "a"), ("x", "y"), ("b", "b")]),
        ("abc", "cab", [(None, "c"), ("a", "a"), ("b", "b"), ("c", None)]),
        ("aba", "aa", [("a", "a"), ("b", None), ("a", "a")]),
        ("ax", "aax", [("a", "a"), (None, "a"), ("x", "x")]),
    ],
)
def test_checklists_line_up_in_order(old, new, rows):
    assert closeout_module._paired(old, new) == rows


def test_pairing_a_long_repetitive_checklist_is_not_quadratic():
    """Count comparisons, not seconds. `SequenceMatcher` took minutes on this input."""
    calls = 0

    class Item(str):
        def __eq__(self, other):
            nonlocal calls
            calls += 1
            return str.__eq__(self, other)

        __hash__ = str.__hash__

    size = 4000
    old, new = ([Item("a" if n % 2 == 0 else f"{side}{n}") for n in range(size)] for side in "bc")
    rows = closeout_module._paired(old, new)
    assert calls < 20 * size
    assert rows[:2] == [("a", "a"), ("b1", "c1")] and len(rows) == size


def test_a_long_repetitive_checklist_is_compared_in_full(workspace_dir, capsys):
    def checklist(side):
        return "".join(f"  - {'a' if n % 2 == 0 else f'{side}{n}'}\n" for n in range(4000))

    edit(workspace_dir, TASK, "  - Graph updates at least once per second\n", checklist("b"))
    approved_history(workspace_dir)
    edit(workspace_dir, TASK, checklist("b"), checklist("c"))
    data = closeout(capsys, workspace_dir)
    row = record(data, "task:netlens/0042")
    assert line(row, "acceptance 1")["wording"] == "unchanged"
    assert line(row, "acceptance 2")["wording"] == "changed"
    assert data["omitted"]["acceptance_items"] >= 3980
