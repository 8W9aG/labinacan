"""Structured data: Google Scholar's tags and Schema.org JSON-LD (#6667)."""

import json
import re
from html.parser import HTMLParser

import pytest

from labinacan import config as cfg
from labinacan.site import build as site_build
from labinacan.site.research import _read_paper
from labinacan.site.structured_data import json_ld, project_doi, read_meta, site_graph
from tests.test_labinacan_config import PYPROJECT, restore  # noqa: F401  (a fixture)

pytestmark = pytest.mark.usefixtures("restore")  # each test moves the config
NO_BRAND = PYPROJECT[: PYPROJECT.index("[tool.labinacan.brand]")]
REPO = "https://github.com/someone/a-project"
META = (
    "title: 'A </script> title'\n"
    "authors:\n- given-names: Ada\n  family-names: Lovelace\n- name: A Project\n"
    "- given-names: Charles\n  family-names: Babbage\n"
    "date-released: 2026-11-24\nlicense: CC-BY-4.0\n"
)
README = (
    "# P\n\nThe abstract.\n\n**Status:** Preprint. Work left: more seeds (#1).\n\n## R\n\nText.\n"
)


class _Head(HTMLParser):
    """The <meta> tags and the JSON-LD blocks of a page."""

    def __init__(self):
        super().__init__()
        self.meta: list[tuple[str, str]] = []
        self.blocks: list[dict] = []
        self._in_ld = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "meta" and a.get("name", "").startswith("citation_"):
            self.meta.append((a["name"], a["content"]))
        self._in_ld = tag == "script" and a.get("type") == "application/ld+json"

    def handle_data(self, data):
        if self._in_ld:
            self.blocks.append(json.loads(data))  # each block must be valid JSON

    def handle_endtag(self, tag):
        self._in_ld = False


def _head(path) -> _Head:
    """Parse the page at ``path``."""
    parser = _Head()
    parser.feed(path.read_text())
    return parser


def _project(tmp_path, cff: str | None = "doi: 10.5281/zenodo.1\n", pyproject=NO_BRAND) -> None:
    """Point the config at a project, with ``cff`` as its root CITATION.cff."""
    (tmp_path / "pyproject.toml").write_text(pyproject)
    if cff is not None:
        (tmp_path / "CITATION.cff").write_text(cff)
    cfg.use(tmp_path / "pyproject.toml")


def _papers(tmp_path, meta: str | None = META, entry: str = "2026-11-24: ", readme=README):
    """A papers/ folder with one paper, ``p``, and its metadata file when ``meta`` is given."""
    papers = tmp_path / "papers"
    (papers / "p").mkdir(parents=True)
    (papers / "README.md").write_text(f"# Papers\n\n- {entry}[P](p/README.md)\n")
    (papers / "p" / "README.md").write_text(readme)
    if meta is not None:
        (papers / "p" / "CITATION.cff").write_text(meta)
    return papers


def _paper_page(tmp_path, **kwargs) -> _Head:
    """Build a site with one paper, and parse the paper's page."""
    papers = _papers(tmp_path, **kwargs)
    site_build.build(tmp_path / "dist", templates=None, papers_dir=papers)
    found = list((tmp_path / "dist" / "research").rglob("p/index.html"))
    assert len(found) == 1
    return _head(found[0])


def test_a_paper_page_has_scholar_tags_that_match_its_citation_cff(tmp_path):
    _project(tmp_path)
    head = _paper_page(tmp_path)
    url = "https://example.org/research/p/index.html"
    assert head.meta == [
        ("citation_title", "A </script> title"),
        ("citation_author", "Ada Lovelace"),  # in the file's order
        ("citation_author", "A Project"),
        ("citation_author", "Charles Babbage"),
        ("citation_publication_date", "2026/11/24"),
        ("citation_abstract_html_url", url),
    ]  # no PDF was printed, so no citation_pdf_url
    [article] = head.blocks
    assert article == {
        "@context": "https://schema.org",
        "@type": "ScholarlyArticle",
        "headline": "A </script> title",
        "name": "A </script> title",
        "author": [
            {"@type": "Person", "name": "Ada Lovelace"},
            {"@type": "Organization", "name": "A Project"},
            {"@type": "Person", "name": "Charles Babbage"},
        ],
        "abstract": "The abstract.",
        "url": url,
        "inLanguage": "en",
        "isAccessibleForFree": True,
        "publisher": {"@type": "Organization", "name": "A Project", "url": "https://example.org/"},
        "datePublished": "2026-11-24",
        "creativeWorkStatus": "Preprint",
        "license": "https://spdx.org/licenses/CC-BY-4.0.html",
    }


def test_a_published_paper_with_a_pdf_and_alphaxiv_links_both(tmp_path, monkeypatch):
    _project(tmp_path)
    monkeypatch.setattr("labinacan.site.paper_pdf.write_pdf", lambda *a: True)
    readme = README.replace("Preprint. Work left: more seeds (#1).", "Published 2026-11-25. Done.")
    meta = META + (
        "identifiers:\n- type: url\n  value: https://www.alphaxiv.org/abs/2611.00001\n"
        "  description: alphaXiv AI Track\n"
    )
    head = _paper_page(tmp_path, readme=readme, meta=meta)
    pdf = "https://example.org/research/p/paper.pdf"
    assert head.meta[-1] == ("citation_pdf_url", pdf)
    [article] = head.blocks
    assert article["creativeWorkStatus"] == "Published"
    assert article["encoding"] == {
        "@type": "MediaObject",
        "contentUrl": pdf,
        "encodingFormat": "application/pdf",
    }
    assert article["sameAs"] == "https://www.alphaxiv.org/abs/2611.00001"


def test_the_title_falls_back_to_the_page_and_optional_fields_are_left_out(tmp_path):
    _project(tmp_path)
    head = _paper_page(tmp_path, meta="authors:\n- name: A Project\n", readme="# P\n\nA.\n")
    assert head.meta == [
        ("citation_title", "P"),
        ("citation_author", "A Project"),
        ("citation_abstract_html_url", "https://example.org/research/p/index.html"),
    ]
    [article] = head.blocks
    assert article["headline"] == "P"
    assert not {"datePublished", "creativeWorkStatus", "license", "encoding", "sameAs"} & set(
        article
    )


@pytest.mark.parametrize(
    ("meta", "entry"),
    [(None, "2026-11-24: "), (META, "Draft: ")],
    ids=["no metadata file", "a draft"],
)
def test_no_metadata_file_or_a_draft_gives_no_structured_data(tmp_path, meta, entry):
    _project(tmp_path)
    head = _paper_page(tmp_path, meta=meta, entry=entry)
    assert head.meta == [] and head.blocks == []


def test_the_home_page_has_the_website_and_organization_with_the_doi(tmp_path):
    _project(tmp_path)
    site_build.build(tmp_path / "dist", templates=None)
    [graph] = _head(tmp_path / "dist" / "index.html").blocks
    website, org = graph["@graph"]
    assert graph["@context"] == "https://schema.org"
    assert website == {
        "@type": "WebSite",
        "@id": "https://example.org/#website",
        "name": "A Project",
        "url": "https://example.org/",
        "description": "Research on something.",
        "inLanguage": "en",
        "publisher": {"@id": "https://example.org/#organization"},
        "identifier": {
            "@type": "PropertyValue",
            "propertyID": "DOI",
            "value": "10.5281/zenodo.1",
            "url": "https://doi.org/10.5281/zenodo.1",
        },
    }
    assert org == {
        "@type": "Organization",
        "@id": "https://example.org/#organization",
        "name": "A Project",
        "url": "https://example.org/",
        "sameAs": [REPO, "https://x.com/aproject/"],
    }  # a project with no brand has no logo


def test_a_project_with_a_brand_has_its_mark_as_logo(tmp_path):
    _project(tmp_path, pyproject=PYPROJECT)
    assert site_graph()["@graph"][1]["logo"] == "https://example.org/assets/mark-32.png"


@pytest.mark.parametrize("cff", [None, "title: x\n", ""], ids=["no file", "no doi", "empty"])
def test_no_doi_gives_no_identifier(tmp_path, cff):
    _project(tmp_path, cff=cff)
    assert project_doi() is None
    assert "identifier" not in site_graph()["@graph"][0]


def test_a_project_with_no_x_names_only_its_repo(tmp_path):
    _project(tmp_path, pyproject=NO_BRAND.replace('X = "https://x.com/aproject/"\n', ""))
    assert site_graph()["@graph"][1]["sameAs"] == [REPO]


def test_json_ld_text_cannot_close_its_script(tmp_path):
    block = str(json_ld({"name": "</script><b>&"}))
    inner = block.removeprefix('<script type="application/ld+json">').removesuffix("</script>")
    assert not re.search("[<>&]", inner)
    assert json.loads(inner) == {"name": "</script><b>&"}


def test_read_meta_reads_a_quoted_date_and_a_paper_reads_it_once(tmp_path):
    _project(tmp_path)
    papers = _papers(tmp_path, meta="date-released: '2026-11-24'\n")
    meta = read_meta(papers / "p")
    assert meta.date == "2026-11-24" and meta.title is None and meta.authors == ()
    assert meta.license is None
    assert _read_paper(papers / "p", REPO).meta == meta
    (papers / "p" / "CITATION.cff").write_text("")
    assert read_meta(papers / "p").date is None
