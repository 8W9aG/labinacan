"""Point labinacan's config at the example project before any module loads."""

from pathlib import Path

import pytest

from labinacan import config

config.use(Path(__file__).parent / "tests" / "example" / "pyproject.toml")


@pytest.fixture(autouse=True)
def _no_pdf_cache(monkeypatch):
    """Keep no paper PDF in the real cache folder. A test that wants the cache sets its own."""
    from labinacan.site.paper_pdf import PDF_CACHE_ENV

    monkeypatch.setenv(PDF_CACHE_ENV, "off")
