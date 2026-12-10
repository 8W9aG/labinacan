"""A DOI or a URL is not personal data, but an email inside a URL still is."""

from __future__ import annotations

import pytest

pytest.importorskip("presidio_analyzer")

from labinacan.sensitive import pii_matches  # noqa: E402
from labinacan.site.pii import REMOVED_TEXT, redact_text  # noqa: E402

JPM_DOIS = ("10.3905/jpm.2016.42.4.059", "10.3905/jpm.2014.40.5.094")


@pytest.mark.parametrize("doi", JPM_DOIS)
@pytest.mark.parametrize(
    "template",
    [
        "doi:{doi}",
        "See https://doi.org/{doi} for the paper.",
        "[López de Prado (2016)](https://doi.org/{doi})",
        "The paper, {doi}, is cited.",
    ],
)
def test_a_doi_is_not_redacted(doi: str, template: str) -> None:
    text = template.format(doi=doi)
    assert pii_matches(text) == ()
    assert redact_text(text) == text


def test_a_number_in_a_url_is_not_redacted() -> None:
    text = "Data at https://example.org/files/2016.42.4.059/table.csv and http://8.8.8.8/x"
    assert redact_text(text) == text


def test_a_phone_beside_a_doi_is_still_redacted() -> None:
    text = "doi:10.3905/jpm.2016.42.4.059 Call +1 212 555 0198 for a copy."
    assert REMOVED_TEXT in redact_text(text)
    assert "10.3905/jpm.2016.42.4.059" in redact_text(text)


def test_a_public_ip_outside_a_url_is_still_redacted() -> None:
    assert (
        redact_text("The server at 8.8.8.8 answered.") == f"The server at {REMOVED_TEXT} answered."
    )


def test_an_email_inside_a_url_is_still_redacted() -> None:
    text = "https://site.org/unsubscribe?email=jane.doe@gmail.com"
    assert "jane.doe@gmail.com" not in redact_text(text)
