"""Write YAML for a patch a person reviews.

PyYAML either escapes every non-ASCII character or writes all of them as they are. A
reviewed patch needs both: `é` and `—` readable, and a no-break space, a combining mark
or a blank filler still shown as `\\_` or `\\u034F`, the way ASCII-only output showed them.
So a character is written as itself only when it is sure to show as itself. Anything else
keeps its escape in a double-quoted scalar on one line, and the value read back is unchanged.

Letters of another script that look like Latin ones (Cyrillic U+0430 for `a`) are written
as they are. Telling those apart needs a confusables table, which this does not carry.
"""

from typing import Any
from unicodedata import bidirectional, category, normalize

import yaml

# Letters and symbols that render as nothing: Hangul fillers, braille blank, null notehead.
_BLANK = frozenset("\u115f\u1160\u2800\u3164\uffa0\U0001d159")
_RIGHT_TO_LEFT = frozenset(("R", "AL", "AN"))


def _shows_as_itself(char: str) -> bool:
    """Whether a non-ASCII character is a visible letter, digit, punctuation mark or symbol.

    Spaces, combining marks, format characters and right-to-left letters are left out:
    they can vanish, merge with a neighbour or reorder the line.
    """
    return (
        category(char)[0] in "LNPS"
        and char not in _BLANK
        and bidirectional(char) not in _RIGHT_TO_LEFT
    )


def _readable(text: str) -> bool:
    """Whether the whole text is composed (NFC) and holds only characters that show."""
    return normalize("NFC", text) == text and all(
        char.isascii() or _shows_as_itself(char) for char in text
    )


class _Dumper(yaml.SafeDumper):
    def write_double_quoted(self, text: str, split: bool = True) -> None:
        if text.isascii():
            super().write_double_quoted(text, split)
            return
        composed = normalize("NFC", text) == text
        body = "".join(self._quoted(char, composed) for char in text)
        self.write_indicator(f'"{body}"', True)

    def _quoted(self, char: str, composed: bool) -> str:
        if char in self.ESCAPE_REPLACEMENTS:
            return "\\" + self.ESCAPE_REPLACEMENTS[char]
        if " " <= char <= "~" or (composed and not char.isascii() and _shows_as_itself(char)):
            return char
        code = ord(char)
        if code <= 0xFF:
            return f"\\x{code:02X}"
        return f"\\u{code:04X}" if code <= 0xFFFF else f"\\U{code:08X}"


def _text(dumper: _Dumper, value: str) -> yaml.ScalarNode:
    style = None if value.isascii() or _readable(value) else '"'
    return dumper.represent_scalar("tag:yaml.org,2002:str", value, style=style)


_Dumper.add_representer(str, _text)


def dump_readable(data: Any, *, width: int | None = None) -> str:
    """Dump block-style YAML in the given key order, escaping only what may not show."""
    return yaml.dump(
        data,
        Dumper=_Dumper,
        sort_keys=False,
        allow_unicode=True,
        width=width,
        default_flow_style=False,
    )
