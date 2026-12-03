"""The cluster maps keep their text at one size while the map fills the width (#5666).

8W9aG/openinterpretability#5666: the literature map's SVG scales with the page, so its
region numbers were 6 px on a phone and 18 px on a wide screen. Each text group now has the
class map-fixed, and _map_theme.html scales it back by --map-unscale.
"""

import re
from pathlib import Path

import labinacan.site

TEMPLATES = Path(labinacan.site.__file__).parent / "templates"
FIXED = re.compile(r'<g\b[^>]*class="[^"]*\bmap-fixed\b.*?</g>', re.S)


def test_every_text_of_the_literature_map_is_in_a_fixed_group():
    template = (TEMPLATES / "literature.html").read_text(encoding="utf-8")
    svg = re.search(r"<svg viewBox=.*?</svg>", template, re.S).group(0)
    fixed = FIXED.findall(svg)
    assert len(fixed) == 2  # the callout card and the region badge
    assert all("transform-origin:" in g for g in fixed)
    assert "<text" not in FIXED.sub("", svg)


def test_the_theme_scales_fixed_groups_back_and_hides_cramped_callouts():
    theme = (TEMPLATES / "_map_theme.html").read_text(encoding="utf-8")
    scale = "transform-box: view-box; transform: scale(var(--map-unscale, 1));"
    assert f".litmap svg .map-fixed {{ {scale} }}" in theme
    assert ".litmap svg.cramped .callout { display: none; }" in theme
    assert 'svg.style.setProperty("--map-unscale", unscale)' in theme
    assert 'unscale > parseFloat(svg.dataset.calloutGrowth || "1")' in theme
    assert "new ResizeObserver(fit).observe(svg)" in theme


def test_a_card_may_grow_until_it_leaves_its_margin():
    from labinacan.site import literature_map_view as v

    assert v.CARD_GROWTH == 1.071  # (14 + 196) / 196, below 1 + 10 / 70 for the gap
    template = (TEMPLATES / "literature.html").read_text(encoding="utf-8")
    assert 'data-callout-growth="{{ callout_growth }}"' in template
