"""The cluster maps keep their text at one size while the map fills the width (#5666).

8W9aG/openinterpretability#5666: the literature map's SVG scales with the page, so its
region numbers were 6 px on a phone and 18 px on a wide screen. Each text group now has the
class map-fixed, and _map_theme.html scales it back by --map-unscale.
"""

import hashlib
import json
import re
from pathlib import Path
from xml.etree import ElementTree

import labinacan.site
from labinacan.site.build import SiteReport, environment, project_links
from labinacan.site.literature_pages import MAP, load_reviews, map_text, render_reviews
from labinacan.site.render import Renderer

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


def _map(tmp_path, paper='"Paper"'):
    """The SVG of a rendered literature map, with one review of each status and one queued."""
    folder = tmp_path / "literature"
    folder.mkdir()
    reviews = {"a": "used", "b": "planned", "c": "not applicable"}
    rows = [f"| [P]({name}.md) (Doe, 2020) | {status} | Why |" for name, status in reviews.items()]
    (folder / "README.md").write_text(
        "# Literature review\n\n## Topic\n\n" + "\n".join(rows) + "\n"
    )
    for name in reviews:
        text = f"# {paper} {name} & more\n\n## Summary\n\nAbout {name}.\n"
        (folder / f"{name}.md").write_text(text)
    placed = [{"name": name, "x": 0.2 + i / 5, "y": 0.5, "region": 1, "neighbours": [],
               "sha256": hashlib.sha256(map_text(folder / f"{name}.md").encode()).hexdigest()}
              for i, name in enumerate(reviews)]  # fmt: skip
    queued = [{"number": 7, "title": 'A "queued" paper', "x": 0.5, "y": 0.8, "region": 1}]
    regions = [{"number": 1, "name": "Topic", "x": 0.5, "y": 0.5, "size": 4}]
    (folder / MAP).write_text(json.dumps({"reviews": placed, "queued": queued, "regions": regions}))
    out = tmp_path / "site"
    common = {**project_links(), "site_title": "A Project", "home_label": "Home", "version": ""}
    render = Renderer(environment(None), out, common, SiteReport(out))
    render_reviews(render, load_reviews(common["repo_url"], folder), folder)
    page = (out / "research" / "literature" / "index.html").read_text()
    return ElementTree.fromstring(re.search(r"<svg viewBox=.*?</svg>", page, re.S).group(0))


def test_each_dot_is_named_by_its_label_and_has_no_native_tooltip(tmp_path):
    """Browsers show an SVG ``<title>`` as a tooltip, which covered the hover card (#23)."""
    svg = _map(tmp_path)
    assert [a.get("aria-label") for a in svg.iter("a")] == [
        'Queued: A "queued" paper (#7)',
        '"Paper" a & more (used)',
        '"Paper" b & more (planned)',
        '"Paper" c & more (not applicable)',
    ]
    assert not list(svg.iter("title"))


def test_the_hover_card_shows_on_keyboard_focus_too():
    theme = (TEMPLATES / "_map_theme.html").read_text(encoding="utf-8")
    for event in ("mouseenter", "focus"):
        assert f'a.addEventListener("{event}", function () {{ show(a); }});' in theme


def test_a_cut_callout_title_shows_in_full_on_the_hover_card(tmp_path):
    title = "Measuring Mutual Fund Performance with Characteristic-Based Benchmarks"
    svg = _map(tmp_path, title)
    (card,) = (g for g in svg.iter("g") if g.get("data-for"))
    lines = [t.text for t in card.iter("text")]
    assert lines[2].endswith("…") and len(lines) == 4  # 3 of the title, and the credit
    (dot,) = (a for a in svg.iter("a") if a.get("data-name") == card.get("data-for"))
    assert dot.get("data-title") == f"{title} a & more"
    theme = (TEMPLATES / "_map_theme.html").read_text(encoding="utf-8")
    assert 'querySelectorAll(".callout [data-for]")' in theme
    assert 'g.addEventListener("mouseenter", function () { show(a); });' in theme
