"""Find credentials, hosts and addresses in plan text, which names files on most lines.

The checks read the text itself, never a masked copy. A match is let through only when all of
it lies inside an ordinary file name or path. The text is read three times: as it is, with
look-alike characters resolved, and without the marks Markdown puts inside words.
"""

import re
from functools import lru_cache
from unicodedata import category

from etat_major.context_pack_text import (
    _CREDENTIAL_PREFIX,
    _LABEL,
    _normalized,
    _private_matches,
)
from etat_major.research_brief import _contains_sensitive
from etat_major.text_safety import public_text, safe

WITHHELD = "(withheld)"
_SHOWN = 1000  # printed text is cut to this length before it is checked
# Code extensions that are also top-level domains. `setup.sh` is read as a file, and any more
# dots, as in `build.example.sh`, make it a host.
_HOST_CODE = "cc|java|md|py|rs|sh|tf"
_CODE = (
    "bash|c|cfg|cjs|cpp|cs|csproj|css|csv|go|gradle|h|hpp|html|ini|js|json|jsonl|jsx|kt|"
    "kts|lock|lua|mdx|mjs|mmd|php|png|proto|pyi|rb|rst|scss|sln|sql|svelte|svg|"
    "swift|toml|ts|tsx|txt|vue|xml|yaml|yml"
)
_NOT_KEY = r"(?!sk-|gh[pousr]|glpat|xox)"
# A folder with a dot inside its name may be a host, so it is not part of a file name here.
_FILE_NAME = re.compile(
    rf"(?<![\w/\\@:.~-]){_NOT_KEY}(?:\.?[\w-]+/)*\.?"
    rf"(?:[\w-]+\.(?:{_HOST_CODE})|[\w-]+(?:\.[\w-]+){{0,2}}\.(?:{_CODE}))(?![\w-]|[./]\w)"
)
_RELATIVE_NAME = re.compile(
    rf"(?<![\w/\\@:.~+=-]){_NOT_KEY}(?:"
    r"\.?(?:[a-z][a-z0-9-]{0,30}/)+(?:[a-z][a-z0-9-]{0,30})?(?![\w/.])"
    r"|[a-z]{1,20}(?:-[a-z]{1,20})+(?![\w-]))"
)
_NAME_RUN = re.compile(r"[\w-]+")
# A word that switches between letters and digits this often is a key and not a name.
_OPAQUE = re.compile(
    r"(?<![A-Za-z0-9])(?=[A-Za-z0-9]{20})[0-9]*(?:[A-Za-z]+[0-9]+){3}|(?i:\b(?:akia|asia)\w{16}\b)"
)
_KEY_LENGTH = 11  # `sk-` and eight more characters; `sk-SK` is a locale
# A word that goes on in letters, such as `tokenizer`, is not a credential word.
_LABEL_WORD = re.compile(_LABEL.pattern + r"s?[0-9]*(?![^\W\d_])")
_NAME_REST = re.compile(r"[\w.-]*")
# What follows the whole name: closing marks, then a separator and a value.
_VALUE_NEXT = re.compile(r"(?i)[^\w\s:=]{0,8}+\s*([:=]|\bis\b)(?=\s*\S)")
_ONLY_LABEL = re.compile(
    r"(?i)(?:(?:x|client|auth|api|access|private|key|token|secret|credential|bearer|pwd"
    r"|pass(?:word|wd|phrase|code))s?[-_.]*)+"
)
_MARKS = re.compile(r"</?[a-z]{1,10}>|[*`~\\]", re.I)
_EDGES = re.compile(r"(?<![^\W_])[-_]+|[-_]+(?![^\W_])")
# The brief check skips a host after a dot. `.env.production.local` is a file.
_LEADING_DOTS = re.compile(r"(?<![\w.])\.+(?=(?!env\.)[^\W_][\w-]*(?:\.[\w-]+){2})")


def _unmarked(text: str) -> str:
    dashes = "".join("-" if category(char) == "Pd" else char for char in text)
    return _LEADING_DOTS.sub("", _EDGES.sub("", _MARKS.sub("", dashes)))


def _file_spans(text: str) -> list[tuple[int, int]]:
    return [match.span() for match in _FILE_NAME.finditer(text)]


def _labelled(text: str) -> bool:
    """Whether a value follows a credential word. A file name before a colon is ordinary.

    Each name is read once, so the time stays linear on a paragraph of any length.
    """
    file_starts = {end: start for start, end in _file_spans(text)}
    name_end = 0
    for label in _LABEL_WORD.finditer(text):
        if label.end() <= name_end:
            continue  # an earlier word of the same name has the same end
        name_end = _NAME_REST.match(text, label.end()).end()
        value = _VALUE_NEXT.match(text, name_end)
        if value and (value[1] == "=" or file_starts.get(name_end, len(text)) > label.start()):
            return True
    return False


def _matched(text: str, name: bool) -> bool:
    spans = _file_spans(text) + [match.span() for match in _RELATIVE_NAME.finditer(text)]

    def ordinary(match: re.Match[str]) -> bool:
        found = match[0]
        if _OPAQUE.search(found):
            return False
        if _CREDENTIAL_PREFIX.match(found) and len(found) >= _KEY_LENGTH:
            return False
        if name and _NAME_RUN.fullmatch(found):
            return True
        return any(a <= match.start() and match.end() <= b for a, b in spans)

    return bool(_private_matches(text, ordinary))


def is_private(text: str, *, file_names: bool = True, name: bool = False) -> bool:
    """Whether text holds a credential, host or address.

    ``file_names`` lets ordinary file names through. ``name`` marks one part of a path, which
    may be long. The time grows with the square of the length, so callers bound it.
    """
    normalized = _normalized(text)
    for form in dict.fromkeys((text, normalized, _unmarked(normalized))):
        found = _matched(form, name) if file_names else _contains_sensitive(form, prose=True)
        if found or _labelled(form):
            return True
    return any(public_text(form, scp_remotes=True) != form for form in (text, normalized))


def announces_value(text: str) -> bool:
    """Whether text ends in a credential label, so that what comes next is its value."""
    plain = _unmarked(_normalized(text)).rstrip()
    return plain.endswith((":", "=", " is")) and _labelled(f"{plain} x")


def only_label(name: str) -> bool:
    """Whether a folder name says nothing but a credential word, as `api-key` does."""
    return bool(_ONLY_LABEL.fullmatch(name))


def shown_text(text: str, *, limit: int) -> str:
    """Return source text for a message, or a placeholder when it holds something private."""
    head = text[:_SHOWN]
    return WITHHELD if is_private(head) else safe(head, limit=limit)


@lru_cache(maxsize=1024)  # each note repeats its source path
def private_name(part: str) -> bool:
    """Whether one part of a source path is, or holds, a host or a credential."""
    return is_private(part, name=True)


def shown_path(rel: str, *, limit: int) -> str:
    """Return a source path for a message, without the parts that hold something private."""
    parts = public_text(rel).split("/")
    return safe("/".join(WITHHELD if private_name(p) else p for p in parts), limit=limit)
