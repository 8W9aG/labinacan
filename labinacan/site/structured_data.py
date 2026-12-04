"""Structured data for search engines: Schema.org JSON-LD, and Google Scholar's tags (#6667).

A paper page gets the Highwire Press ``citation_*`` tags, which Google Scholar indexes, and a
``ScholarlyArticle`` block. The home page gets the site's ``WebSite`` and ``Organization``.
Every value comes from a file that the project keeps already: each paper's metadata file
(``CITATION.cff``), the project's root ``CITATION.cff`` and ``[tool.labinacan]``.

A project with its own template environment calls :func:`register` on it.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

import yaml
from jinja2 import Environment
from markupsafe import Markup

from labinacan.config import config

if TYPE_CHECKING:
    from labinacan.site.research import Paper

SCHEMA = "https://schema.org"
SPDX = "https://spdx.org/licenses/{}.html"  # the page of an SPDX licence ID, such as MIT
DOI = "https://doi.org/{}"

# JSON-LD sits in a <script> element. These escapes stop any text from closing it.
_SCRIPT_SAFE = str.maketrans({"<": "\\u003c", ">": "\\u003e", "&": "\\u0026"})


@dataclass(frozen=True)
class Author:
    """One author of a paper, from its metadata file."""

    name: str
    group: bool = False  # an organisation: the file gives a "name", not a person's names


@dataclass(frozen=True)
class PaperMeta:
    """The fields of a paper's metadata file that the structured data reads."""

    title: str | None  # None when the file has no title: the page's title is used
    authors: tuple[Author, ...] = ()
    date: str | None = None  # "date-released", as YYYY-MM-DD
    license: str | None = None  # an SPDX ID, such as "CC-BY-4.0"


def read_meta(folder: Path) -> PaperMeta | None:
    """Read the paper's metadata file, ``CITATION.cff`` or the one ``paper_meta`` names.

    Args:
        folder: The paper's folder.

    Returns:
        The metadata, or None when the folder has no such file.
    """
    path = folder / config().paper_meta
    if not path.is_file():
        return None
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    authors = tuple(
        Author(a["name"], group=True)
        if a.get("name")
        else Author(" ".join(filter(None, (a.get("given-names"), a.get("family-names")))))
        for a in data.get("authors") or []
    )
    date = data.get("date-released")  # YAML reads an unquoted date as a date
    return PaperMeta(
        title=data.get("title"),
        authors=authors,
        date=str(date) if date else None,
        license=data.get("license"),
    )


def json_ld(data: dict[str, Any]) -> Markup:
    """One JSON-LD ``<script>`` block.

    Args:
        data: The Schema.org object, with its ``@context``.

    Returns:
        The block, safe to put in the page as it is.

    Examples:
        >>> str(json_ld({"name": "</script>"}))
        '<script type="application/ld+json">{"name": "\\\\u003c/script\\\\u003e"}</script>'
    """
    text = json.dumps(data, ensure_ascii=False).translate(_SCRIPT_SAFE)
    # The text holds no "<", ">" or "&" now, so it can't open or close a tag.
    return Markup(f'<script type="application/ld+json">{text}</script>')  # noqa: S704


def _person(author: Author) -> dict[str, str]:
    """An author as a Schema.org ``Person`` or ``Organization``."""
    return {"@type": "Organization" if author.group else "Person", "name": author.name}


def _publisher() -> dict[str, str]:
    """The project, as the publisher of its pages."""
    return {"@type": "Organization", "name": config().name, "url": config().site_url}


def scholarly_article(paper: Paper, url: str, pdf: bool) -> dict[str, Any] | None:
    """The ``ScholarlyArticle`` of a paper page.

    Args:
        paper: The paper.
        url: The page's URL.
        pdf: The page links a PDF, ``paper.pdf`` next to it.

    Returns:
        The object, or None for a draft or a paper with no metadata file.
    """
    meta = paper.meta
    if paper.draft or meta is None:
        return None
    article: dict[str, Any] = {
        "@context": SCHEMA,
        "@type": "ScholarlyArticle",
        "headline": meta.title or paper.title,
        "name": meta.title or paper.title,
        "author": [_person(a) for a in meta.authors],
        "abstract": paper.summary,
        "url": url,
        "inLanguage": "en",
        "isAccessibleForFree": True,
        "publisher": _publisher(),
    }
    if meta.date:
        article["datePublished"] = meta.date
    if paper.status is not None:
        article["creativeWorkStatus"] = "Published" if paper.status.published else "Preprint"
    if meta.license:
        article["license"] = SPDX.format(meta.license)
    if pdf:
        article["encoding"] = {
            "@type": "MediaObject",
            "contentUrl": url.removesuffix("index.html") + "paper.pdf",
            "encodingFormat": "application/pdf",
        }
    if paper.alphaxiv_url:
        article["sameAs"] = paper.alphaxiv_url
    return article


def scholar_tags(paper: Paper, url: str, pdf: bool) -> Markup:
    """The Highwire Press ``citation_*`` tags of a paper page, for Google Scholar.

    Args:
        paper: The paper.
        url: The page's URL.
        pdf: The page links a PDF, ``paper.pdf`` next to it.

    Returns:
        The ``<meta>`` tags, one per line, or nothing for a draft or a paper with no
        metadata file.
    """
    meta = paper.meta
    if paper.draft or meta is None:
        return Markup("")
    tags = [("citation_title", meta.title or paper.title)]
    tags += [("citation_author", a.name) for a in meta.authors]  # in the file's order
    if meta.date:
        tags.append(("citation_publication_date", meta.date.replace("-", "/")))
    tags.append(("citation_abstract_html_url", url))
    if pdf:
        tags.append(("citation_pdf_url", url.removesuffix("index.html") + "paper.pdf"))
    return Markup("\n  ").join(
        Markup('<meta name="{}" content="{}">').format(name, value) for name, value in tags
    )


def project_doi() -> str | None:
    """The concept DOI in the project's root ``CITATION.cff``, or None when it has none.

    Returns:
        The DOI, such as ``10.5281/zenodo.1``.
    """
    path = config().root / "CITATION.cff"
    if not path.is_file():
        return None
    return (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("doi") or None


def site_graph() -> dict[str, Any]:
    """The home page's ``WebSite`` and ``Organization``.

    Returns:
        A JSON-LD graph: the site, with the project's DOI when it has one, and the project
        as its publisher, with its repository and X account.
    """
    c = config()
    org_id, site_id = c.site_url + "#organization", c.site_url + "#website"
    website: dict[str, Any] = {
        "@type": "WebSite",
        "@id": site_id,
        "name": c.name,
        "url": c.site_url,
        "description": c.description[:1].upper() + c.description[1:],
        "inLanguage": "en",
        "publisher": {"@id": org_id},
    }
    if doi := project_doi():
        website["identifier"] = {
            "@type": "PropertyValue",
            "propertyID": "DOI",
            "value": doi,
            "url": DOI.format(doi),
        }
    org = {
        "@type": "Organization",
        "@id": org_id,
        "name": c.name,
        "url": c.site_url,
        "sameAs": [u for u in (c.repo_url, c.x_url) if u],
    }
    if c.brand is not None:
        org["logo"] = c.site_url + "assets/mark-32.png"
    return {"@context": SCHEMA, "@graph": [website, org]}


def register(env: Environment) -> Environment:
    """Give the templates ``json_ld``, ``scholar_tags``, ``scholarly_article`` and ``site_graph``.

    Args:
        env: The site's template environment, changed in place.

    Returns:
        The same environment.
    """
    env.globals.update(
        json_ld=json_ld,
        scholar_tags=scholar_tags,
        scholarly_article=scholarly_article,
        site_graph=site_graph,
    )
    return env
