"""A forked child of the build saves the matches that it finds (openinterpretability#13791)."""

from __future__ import annotations

import multiprocessing
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest

from labinacan.site import parallel, pii

pytestmark = pytest.mark.skipif(
    "fork" not in multiprocessing.get_all_start_methods(), reason="the children are forks"
)


@pytest.fixture
def cache(tmp_path: Path):
    """Point the match cache at a new folder, with no unsaved match, and restore it after."""
    before = (pii._settings.cache_dir, pii._settings.name, dict(pii._found))
    pii._found.clear()  # earlier tests' searches, which a fork would copy and save
    pii.configure(lambda: tmp_path, "test.sensitive")
    yield tmp_path
    pii.configure(*before[:2])
    pii._found.clear()
    pii._found.update(before[2])


def _found_in_child(text_hash: str) -> None:
    """Record one match, as a search in a child does, in the child's memory only."""
    pii._found[text_hash] = ((0, 1),)


def _saved(folder: Path) -> set[str]:
    """Return the text hashes in the folder's cache file."""
    (path,) = folder.glob("spans-*.sqlite")
    with sqlite3.connect(path) as db:
        return {row[0] for row in db.execute("SELECT text_hash FROM spans")}


def test_a_background_child_saves_its_matches(cache: Path) -> None:
    result = parallel.in_background(lambda: _found_in_child("background") or 7, jobs=2)
    assert result() == 7
    assert _saved(cache) == {"background"}
    assert pii._found == {}  # the parent found nothing itself


def test_each_page_worker_saves_its_matches(cache: Path) -> None:
    render = SimpleNamespace(jobs=2, report=SimpleNamespace(pages=[]))

    def page(name: str) -> None:
        _found_in_child(name)
        render.report.pages.append(Path(name))

    parallel.render_in_parallel(render, page, [("a",), ("b",), ("c",)])
    assert render.report.pages == [Path("a"), Path("b"), Path("c")]
    assert _saved(cache) == {"a", "b", "c"}
