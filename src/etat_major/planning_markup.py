"""Escaped HTML fragments shared by the Planning page renderers."""

from html import escape


def code(value: str) -> str:
    return f"<code>{escape(value)}</code>"


def state(value: str) -> str:
    value = escape(value)
    return f'<span class="state" data-state="{value}">{value}</span>'


def anchor(kind: str, value: str) -> str:
    return escape(f"{kind}-{value.replace('/', '-')}")


def link(kind: str, value: str, label: str) -> str:
    return f'<a href="#{anchor(kind, value)}">{escape(label)}</a>'


def bullets(items: list[str]) -> str:
    return "<ul>" + "".join(f"<li>{item}</li>" for item in items) + "</ul>"
