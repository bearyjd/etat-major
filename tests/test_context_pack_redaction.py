"""A context pack never prints a credential value that a research brief would refuse."""

import time

import pytest

from context_pack_support import pack, quoted
from etat_major.context_pack_text import quote
from etat_major.research_brief import _contains_sensitive
from snapshot_support import feature, task

VALUE = "hunter2-Prod"
LEAKS = [
    # The value is on a later line.
    f"The staging password is:\n{VALUE}",
    f"password: |\n  {VALUE}",
    f"token: >-\n\n  {VALUE}",
    f"secret: ```\n{VALUE}\n```",
    f"password:\n{VALUE}",
    f"**password:** \n{VALUE}",
    f"db.secret:|\n{VALUE}",
    f"password: first\n{VALUE}",
    f"-----BEGIN RSA PRIVATE KEY-----\n{VALUE}\n-----END RSA PRIVATE KEY-----",
    # The label ends a dotted name.
    f"db.password: {VALUE}",
    f"vault.secret is {VALUE}",
    f"see my.password = {VALUE}",
    f"the api.apikey: {VALUE}",
    f"db.password.old: {VALUE}",
    f"password.txt: {VALUE}",
    f"db.pass\u200bword: {VALUE}",
    f"db.ｐａｓｓｗｏｒｄ: {VALUE}",
    # The label is part of a long lowercase name.
    f"prod-database-admin-password-for-the-app: {VALUE}",
    f"prod-database-admin-password-for-the-app\n{VALUE}",
    f"deploy-service-production-admin-password: {VALUE}",
    f"the-shared-staging-database-admin-password is {VALUE}",
    f"rotate_the_old_production_api_key: {VALUE}",
    f"the-internal-production-bastion-host: {VALUE}",
    f"run the-internal-production-bastion-ssh {VALUE}",
    f"10.11.12.13: {VALUE}",
    # Another private part would hide the label or be the only reason for a refusal.
    f"on 10.11.12.13 the `password`: {VALUE}",
    f"/srv/api key is:\n{VALUE}",
    f"https://x.example.org/passwd` is {VALUE}",
    f"host: access key.txt: |\n{VALUE}",
]


@pytest.mark.parametrize("text", LEAKS)
def test_a_credential_value_is_never_printed(tmp_path, capsys, text):
    assert _contains_sensitive(text, prose=True)
    text = f"Before\n{text}"
    shown = quote(text).lines
    assert VALUE not in shown and "hunter2" not in shown
    assert not shown or "[redacted" in shown
    task(tmp_path, "0002", title="t", body=text, acceptance=[text])
    feature(tmp_path, "0031", problem=text, tasks=["task:demo/0002"])
    assert "hunter2" not in pack(capsys, tmp_path)


def test_a_credential_label_says_the_rest_of_the_text_is_gone(tmp_path, capsys):
    task(tmp_path, "0002", title="t", body="Keep this.\nThe password is:\nx\nMore.")
    rows = quoted(pack(capsys, tmp_path))
    assert rows["From `task:demo/0002`, notes:"] == (
        "Keep this.\nThe [redacted to the end of this text]"
    )


@pytest.mark.parametrize(
    "text",
    [
        "Move src/features/planning/detail_screen/graph to cli.py: test",
        "Rename token.py and design-tokens.json, then the token table",
        "Wait… then read ½ of docs/PLANNING.md",
    ],
)
def test_ordinary_names_stay_readable(text):
    assert quote(text).lines == f"> {text}"


def test_text_after_a_host_name_stays_readable():
    assert quote("Ask db.example.org first\nthen go").lines == "> Ask [redacted] first\n> then go"


@pytest.mark.parametrize(
    "text",
    [
        "a-" + "b" * 40,  # the outer name looks ordinary, its last word does not
        "docs/" + "b" * 40 + "/x",
        "a-b-c-sk-abcdefgh-the-long-lowercase-name",
        "a@b@c is hunter2",  # only the second match is followed by the value
    ],
)
def test_private_text_inside_another_match_is_redacted(text):
    shown = quote(f"See {text}").lines
    assert "[redacted" in shown
    assert not any(part in shown for part in ("bbbb", "sk-a", "hunter2"))


UNITS = ["a-", "a/", "A-", "sk-", "sk-a", "a.a ", "a@", "㏂", "1:", "ssh "]
UNITS += ["pwd", "tokenis", "token:", "password-"]


@pytest.mark.parametrize("unit", UNITS)
def test_the_scan_of_many_full_fields_stays_quick(unit):
    started = time.process_time()
    for number in range(40):
        quote((f"x{number} " + unit * 2000)[:1990])
    assert time.process_time() - started < 4  # a quadratic scan takes far longer
