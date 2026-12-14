"""YAML for a patch a person reviews: accents readable, anything unclear still an escape."""

from datetime import date
from unicodedata import category

import pytest
import yaml

from etat_major.text_safety import safe
from etat_major.yaml_text import dump_readable

# Unicode Default_Ignorable_Code_Point (DerivedCoreProperties), plus the braille blank.
_RENDER_AS_NOTHING = (
    (0x00AD, 0x00AD),
    (0x034F, 0x034F),
    (0x061C, 0x061C),
    (0x115F, 0x1160),
    (0x17B4, 0x17B5),
    (0x180B, 0x180F),
    (0x200B, 0x200F),
    (0x202A, 0x202E),
    (0x2060, 0x206F),
    (0x2800, 0x2800),
    (0x3164, 0x3164),
    (0xFE00, 0xFE0F),
    (0xFEFF, 0xFEFF),
    (0xFFA0, 0xFFA0),
    (0xFFF0, 0xFFF8),
    (0x1BCA0, 0x1BCA3),
    (0x1D173, 0x1D17A),
    (0xE0000, 0xE0FFF),
)


def _line(text):
    """Return how one list entry is written."""
    dumped = dump_readable({"k": [text]})
    assert yaml.safe_load(dumped) == {"k": [text]}
    return dumped.removeprefix("k:\n- ").removesuffix("\n")


@pytest.mark.parametrize(
    "text",
    [
        "Latence visible à l'état — prêt",
        "« Durée » ≤ 5 ms, coût 3 €, 20 °C",
        "Ærøskøbing, Zürich, Łódź, Ελληνικά, Привет",
        "日本語のテキスト と ガ",
        "Résumé: prêt",
        "état",
        "Done ✓ 🚀",
    ],
)
def test_visible_text_is_written_as_itself(text):
    assert text in _line(text)
    assert "\\" not in _line(text)


@pytest.mark.parametrize(
    ("char", "escape"),
    [
        ("\u00a0", "\\_"),  # no-break space
        ("\u202f", "\\u202F"),  # narrow no-break space
        ("\u2003", "\\u2003"),  # em space
        ("\u3000", "\\u3000"),  # ideographic space
        ("\u034f", "\\u034F"),  # combining grapheme joiner
        ("\u115f", "\\u115F"),  # Hangul fillers
        ("\u1160", "\\u1160"),
        ("\u3164", "\\u3164"),
        ("\uffa0", "\\uFFA0"),
        ("\u2800", "\\u2800"),  # braille blank
        ("\U0001d159", "\\U0001D159"),  # musical null notehead
        ("\u17b4", "\\u17B4"),  # Khmer inherent vowel
        ("\ufe00", "\\uFE00"),  # variation selectors
        ("\ufe0f", "\\uFE0F"),
        ("\U000e0100", "\\U000E0100"),
        ("\U00016fe4", "\\U00016FE4"),  # Khitan filler
        ("\u0301", "\\u0301"),  # combining acute accent
        ("\u212a", "\\u212A"),  # Kelvin sign, which looks like K
        ("\u05d0", "\\u05D0"),  # Hebrew and Arabic letters reorder the line
        ("\u0627", "\\u0627"),
    ],
)
def test_a_character_that_may_not_show_as_itself_stays_an_escape(char, escape):
    line = _line(f"Sa{char}me")
    assert char not in line
    assert line == f'"Sa{escape}me"'


def test_only_the_unclear_characters_are_escaped():
    assert _line("Latence visible\u00a0: prête\u202f?") == '"Latence visible\\_: prête\\u202F?"'
    assert _line('Dit\u00a0: "prêt" \\ fin') == '"Dit\\_: \\"prêt\\" \\\\ fin"'


def test_lookalike_entries_stay_distinguishable():
    dumped = dump_readable({"k": ["Same", "Same\u00a0", "Sa\u034fme", "été", "e\u0301te\u0301"]})
    assert dumped == 'k:\n- Same\n- "Same\\_"\n- "Sa\\u034Fme"\n- été\n- "e\\u0301te\\u0301"\n'


def test_text_that_is_not_composed_is_escaped_as_a_whole():
    # Two jamo that each show as themselves, yet together render like the syllable U+D558.
    assert _line("\u1112\u1161") == '"\\u1112\\u1161"'
    assert _line("\ud558") == "\ud558"
    assert _line("é K\u212a") == '"\\xE9 K\\u212A"'


@pytest.mark.parametrize("width", [None, 2**20])
def test_ascii_output_is_what_pyyaml_writes(width):
    data = {
        "id": "0042",
        "title": "Show recent latency: now",
        "target_date": date(2027, 3, 1),
        "priority": 2,
        "empty": None,
        "flags": [True, "yes", " padded ", "it's", 'say "hi"', "a\nb", "a\n b", "x" * 200, ""],
        "acceptance": [{"id": "a1", "text": "Graph updates. " * 12}],
        "depends_on": ["0041"],
    }
    expected = yaml.safe_dump(data, sort_keys=False, allow_unicode=False, width=width)
    assert dump_readable(data, width=width) == expected


def test_every_character_round_trips_and_none_that_renders_as_nothing_is_written_raw():
    points = [*range(0x80, 0x3400), *range(0x3400, 0x10000, 7), *range(0x10000, 0x110000, 331)]
    points += [p for low, high in _RENDER_AS_NOTHING for p in range(low, min(high, low + 40) + 1)]
    texts = [f"a{chr(p)}b" for p in points if not 0xD800 <= p <= 0xDFFF]
    # Only text that passes the proposal checks reaches the writer.
    texts = [text for text in texts if safe(text) == text]
    dumped = dump_readable(texts)
    assert yaml.safe_load(dumped) == texts
    raw = {char for char in dumped if not char.isascii()}
    assert all(category(char)[0] in "LNPS" for char in raw)
    hidden = {chr(p) for low, high in _RENDER_AS_NOTHING for p in range(low, high + 1)}
    assert not raw & hidden
    assert len(raw) > 5000
