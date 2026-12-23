"""Personal data in imported request text is redacted; ordinary numbers stay."""

import pytest

from etat_major.request_redaction import redact_personal, redact_url

PHONE = "[redacted phone]"
EMAIL = "[redacted email]"


@pytest.mark.parametrize(
    "number",
    [
        "06 12 34 56 78",
        "06.12.34.56.78",
        "0612345678",
        "079 123 45 67",
        "079/123 45 67",
        "020 7946 0958",
        "0041 79 123 45 67",
        "00 33 6 12 34 56 78",
        "1-555-123-4567",
        "5551234567",
        "612 345 678",
        "+41 (0)79 123 45 67",
        "+41 - 79 - 123 45 67",
        "079\u2013123\u201345\u201367",
    ],
)
def test_phone_numbers_are_redacted(number):
    assert redact_personal(f"Call {number}.") == f"Call {PHONE}."


@pytest.mark.parametrize(
    "address",
    [
        "jane@example.com",
        "jane&#64;example.com",
        "jane&#x40;example&#46;com",
        "jane&commat;example&period;com",
        '"jane doe"@example.com',
        "first/last@example.com",
        "a!#$%&*=?^`{|}~b@example.com",
        "jane@[10.1.2.3]",
    ],
)
def test_email_addresses_are_redacted(address):
    assert redact_personal(f"Mail {address} today") == f"Mail {EMAIL} today"


@pytest.mark.parametrize(
    "handle",
    ["@j.smith", "@john.smith", "@jane.bsky.social", "@j.o.smith", "@john..smith", "@a_.smith"],
)
def test_no_part_of_a_dotted_handle_is_left(handle):
    assert redact_personal(f"Ask {handle}. Then") == "Ask [redacted handle]. Then"


def test_a_dotted_handle_in_a_url_query_is_cut():
    assert redact_url("https://example.org/u?by=@j.smith") == "https://example.org/u"


def test_no_part_of_a_federated_handle_is_left():
    assert "example" not in redact_personal("Ask @jane@social.example today")


@pytest.mark.parametrize("text", ["My router is 10.1.2.3.", "At...10.1.2.3", "10.1.2.3."])
def test_ipv4_next_to_full_stops_is_redacted(text):
    assert "10.1.2.3" not in redact_personal(text)


def test_date_next_to_a_number_keeps_the_date():
    assert redact_personal("On 2026-01-02 0612345678") == f"On 2026-01-02 {PHONE}"


@pytest.mark.parametrize(
    "text",
    [
        "Since 2026-01-02 14:00 version 1.2.3.4.5 scans 65536 hosts in 100-200 ms",
        "From 2026-01-02 - 2026-02-02, or 10/12/2026 09:00",
        "Support 3 000 000 rows and 12345678 ids &lt;here&gt;",
    ],
)
def test_ordinary_numbers_stay(text):
    assert redact_personal(text) == text


def test_url_in_text_goes_as_one_location():
    text = "See https://example.org/status/1234567890123/jane and http://10.1.2.3/jane now"
    assert redact_personal(text) == "See [redacted location] and [redacted location] now"


@pytest.mark.parametrize(
    "url",
    [
        "https://example.org/status/1234567890123456789",
        "https://example.org/item?id=1234567890",
        "https://example.org/@jane/post",
        "https://example.org/a#comment-1234567890",
    ],
)
def test_source_urls_with_ids_are_kept(url):
    assert redact_url(url) == url


def test_source_urls_with_national_numbers_are_dropped_or_cut():
    assert redact_url("https://example.org/u/0612345678") is None
    assert redact_url("https://example.org/u?tel=0612345678") == "https://example.org/u"


def test_a_number_right_after_a_date_is_redacted():
    assert redact_personal("2026-01-02 06 12 34 56 78") == f"2026-01-02 {PHONE}"


def test_a_file_url_with_spaces_leaves_no_tail():
    assert "Doe" not in redact_personal("Log file:///home/x/Jane Doe.txt")
