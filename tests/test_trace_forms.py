"""``etat-major trace`` accepts feature, code and record references side by side."""

import pytest

from code_trace_helpers import FILE_REF, HISTORY_COMPONENT, HISTORY_SYMBOL

SHAPE_KEYS = {"feature", "code", "subject"}


@pytest.mark.parametrize(
    ("ref", "key", "heading"),
    [
        ("feature:netlens/0031", "feature", "feature:netlens/0031  "),
        (HISTORY_COMPONENT, "code", "CODE\n"),
        (FILE_REF, "code", "CODE\n"),
        (HISTORY_SYMBOL, "code", "CODE\n"),
        ("research:0007", "subject", "CONSEQUENCES OF research:0007\n"),
        ("decision:0012", "subject", "CONSEQUENCES OF decision:0012\n"),
    ],
)
def test_each_reference_kind_has_exactly_one_shape(trace_json, trace_text, ref, key, heading):
    assert SHAPE_KEYS & trace_json(ref)["data"].keys() == {key}
    assert trace_text(ref).out.startswith(heading)


def test_unsupported_kind_names_every_accepted_form(trace_json):
    (issue,) = trace_json("task:netlens/0042", status=2)["issues"]
    for form in ("feature:", "component:", "fp:f:", "trail:", "research:", "decision:"):
        assert form in issue["message"]
