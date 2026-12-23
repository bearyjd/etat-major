"""Build small JUnit files shaped like the recorded one in fixtures/junit/pytest-real.xml."""

from pathlib import Path
from xml.sax.saxutils import quoteattr

REAL = Path(__file__).parent / "fixtures" / "junit" / "pytest-real.xml"
ITEM = "etat-major.acceptance"
REVISION = "etat-major.revision"
FEATURE = "feature:netlens/0031"


def prop(name, value):
    return f"<property name={quoteattr(name)} value={quoteattr(value)} />"


def case(name, *refs, result="", revision=None, attributes=""):
    props = [prop(ITEM, ref) for ref in refs]
    props += [prop(REVISION, revision)] if revision else []
    body = f"<properties>{''.join(props)}</properties>" if props else ""
    return (
        f'<testcase classname="test_scan" name={quoteattr(name)} {attributes}>'
        f"{body}{result}</testcase>"
    )


def suite(*cases, revision=None):
    props = f"<properties>{prop(REVISION, revision)}</properties>" if revision else ""
    return f'<testsuite name="pytest">{props}{"".join(cases)}</testsuite>'


def write(path, *suites):
    path.write_text(f"<testsuites>{''.join(suites)}</testsuites>", encoding="utf-8")
    return path
