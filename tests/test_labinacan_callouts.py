"""Each callout card's text stays inside the card, and a cut text says so (#22)."""

import pytest

from labinacan.site import literature_map_view as v
from labinacan.site.text_width import ITALIC, text_width

DESTROY = "Does Academic Research Destroy Stock Return Predictability?"
DANIEL = "Measuring Mutual Fund Performance with Characteristic-Based Benchmarks"
LONG_HYPHENS = "State-of-the-art-and-well-beyond-it-all forecasts"
TITLES = [
    DESTROY,
    DANIEL,
    LONG_HYPHENS,
    "W" * 40,
    "W" * 40 + " and more words that go on for longer than the three lines of a card",
    "MAXIMUM WARMTH MEMORY WINDOWS WITH MOMENTUM",
    "Über die Größe — naïve Schätzung",
    "漢字" * 20,
    "Short",
]


def _card(title, credit="Doe, 2020"):
    point = v.Point("a", title, "used", 300, 300, credit=credit)
    return v._stack([point], v.CARD_X)[0]


@pytest.mark.parametrize("title", TITLES)
def test_every_title_line_fits_its_card(title):
    card = _card(title)
    assert 1 <= len(card.lines) <= v.CARD_LINES
    for line in card.lines:
        assert text_width(line, card.title_size(line)) <= v.CARD_INNER
    assert card.height == v.CARD_LINE * (len(card.lines) + 1) + 14


def test_a_title_that_fits_is_whole_and_a_longer_one_ends_with_an_ellipsis():
    assert " ".join(_card(DESTROY).lines) == DESTROY
    cut = _card(DANIEL).lines
    assert len(cut) == v.CARD_LINES and cut[-1].endswith("…")
    assert DANIEL.startswith(" ".join(cut).rstrip("…"))


def test_a_word_wider_than_a_line_breaks_at_a_hyphen_or_is_set_smaller():
    card = _card(LONG_HYPHENS)
    assert card.lines[0].endswith("-")
    assert all(card.title_size(line) == v.TITLE_SIZE for line in card.lines)
    wide = _card("W" * 40)
    assert wide.lines == ("W" * 40,) and wide.title_size(wide.lines[0]) < v.TITLE_SIZE


@pytest.mark.parametrize(
    ("credit", "shown"),
    [
        ("McLean & Pontiff, 2016", "McLean & Pontiff, 2016"),
        ("Daniel, Grinblatt, Titman and Wermers, 1997", "Daniel et al., 1997"),
        ("Featherstonehaugh & Wolstenholme, 1997", "Featherstonehaugh et al., 1997"),
        ("World Organisation for Wide Measurements, 2020", "World Organisation for Wide…"),
        ("A credit with no year that is wider than a card", "A credit with no year that is…"),
    ],
)
def test_the_credit_is_shortened_then_cut(credit, shown):
    card = _card("T", credit)
    assert card.credit == shown
    assert text_width(card.credit, v.CREDIT_SIZE, ITALIC) <= v.CARD_INNER
