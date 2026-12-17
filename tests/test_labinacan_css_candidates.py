"""The words that the stylesheet build takes from a site's pages (labinacan.site.css).

The scan uses two patterns and splits each different text once (#13791 of
8W9aG/openinterpretability). These tests require the same words as the earlier scan, which
used one pattern with two alternatives and split each match.
"""

import re

from labinacan.site import css

# The earlier scan's pattern, kept here only to compare against.
ONE_PATTERN = re.compile(r'class="([^"]*)"|<script\b[^>]*>(.*?)</script\b[^>]*>', re.S | re.I)

PAGES = {
    "a/p.html": (
        '<p class="text-sm dark:text-slate-400">Body words stay out</p>'
        "<script>row.className = 'bg-status-verified px-2';</script>"
        "<SCRIPT type=module>x.className = 'mt-3'</SCRIPT >"
        "<script>y.className = 'mb-4'</script\t\n bar>"
    ),
    "b/q.html": (
        '<div class="text-sm dark:text-slate-400"><span class="font-mono">x</span></div>'
        "<script>el.innerHTML = '<b class=\"text-red-700\">!</b>';</script>"
    ),
    "c/r.html": '<p class="text-sm">Only words that repeat from another page</p>',
}


def one_pattern_scan(site):
    """The words that the earlier scan found under ``site``."""
    found = set()
    for path in site.rglob("*.html"):
        for attr, script in ONE_PATTERN.findall(path.read_text()):
            found.update(css.WORD.findall(attr or script))
    for path in site.rglob("*.js"):
        found.update(css.WORD.findall(path.read_text()))
    return found


def test_the_scan_finds_the_words_that_the_one_pattern_scan_found(tmp_path):
    for name, page in PAGES.items():
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).write_text(page)
    (tmp_path / "app.js").write_text('el.classList.add("underline")')
    found = css.candidates(tmp_path)
    assert found == one_pattern_scan(tmp_path)
    assert {"text-sm", "dark:text-slate-400", "px-2", "font-mono", "underline"} <= found
    assert {"mt-3", "mb-4", "text-red-700"} <= found  # upper case, end-tag text, class in a script
    assert "Body" not in found  # page text is not a class


def test_a_site_with_no_pages_has_no_words(tmp_path):
    assert css.candidates(tmp_path) == set()
