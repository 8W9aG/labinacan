"""Each paper's PDF is kept by its inputs, and printed again only when they change.

open-familyoffice#3339: a build copies the PDF of an earlier build with the same print page,
module and Chrome, and starts no Chrome for it. The rest print in a few threads.
"""

import hashlib
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from labinacan import config as cfg
from labinacan.site import build as site_build
from labinacan.site import paper_pdf, sections
from tests.test_labinacan_config import PYPROJECT, restore  # noqa: F401  (a fixture)


@pytest.fixture
def chrome(monkeypatch):
    """A fake Chrome. Each print writes a PDF from the page and from ``state["run"]``.

    The run stands for the time that real Chrome puts in each PDF: two prints of one page
    in two runs differ, as they do with real Chrome. Returns the state, with each page that
    was printed in ``state["printed"]``.
    """
    state = {"run": 1, "version": "Google Chrome 140.0", "printed": [], "fail": set()}

    def run(args, **kw):
        if args[1:] == ["--version"]:
            return SimpleNamespace(returncode=0, stdout=state["version"].encode(), stderr=b"")
        page = Path(args[-1].removeprefix("file://"))
        state["printed"].append(page.parent.name)
        if page.parent.name not in state["fail"]:
            out = next(a.split("=", 1)[1] for a in args if a.startswith("--print-to-pdf="))
            digest = hashlib.sha256(page.read_bytes()).hexdigest()
            Path(out).write_bytes(f"%PDF-1.4 {digest} run {state['run']}".encode())
        return SimpleNamespace(returncode=0, stderr=b"")

    monkeypatch.setattr(paper_pdf.subprocess, "run", run)
    monkeypatch.setattr(paper_pdf, "chrome", lambda: "chrome")
    paper_pdf.chrome_version.cache_clear()
    yield state
    paper_pdf.chrome_version.cache_clear()


@pytest.fixture
def project(tmp_path, restore, monkeypatch):  # noqa: F811  (the fixture above)
    """A project with three papers, and a PDF cache in ``tmp_path / "cache"``."""
    no_brand = PYPROJECT[: PYPROJECT.index("[tool.labinacan.brand]")]
    (tmp_path / "pyproject.toml").write_text(no_brand)
    cfg.use(tmp_path / "pyproject.toml")
    papers = tmp_path / "papers"
    for slug in ("a", "b", "c"):
        (papers / slug).mkdir(parents=True)
        (papers / slug / "README.md").write_text(f"# Paper {slug}\n\nText of {slug}.\n")
    index = "".join(f"- 2026-12-0{i}: [{s}]({s}/README.md)\n" for i, s in enumerate("abc", 1))
    (papers / "README.md").write_text(f"# Papers\n\n{index}")
    monkeypatch.setenv(paper_pdf.PDF_CACHE_ENV, str(tmp_path / "cache"))
    return tmp_path


def _build(project: Path, name: str) -> Path:
    out = project / name
    site_build.build(out, papers_dir=project / "papers", pdfs=True)
    return out


def _files(out: Path) -> dict[str, bytes]:
    return {p.relative_to(out).as_posix(): p.read_bytes() for p in out.rglob("*") if p.is_file()}


def _pdfs(out: Path) -> dict[str, bytes]:
    return {k: v for k, v in _files(out).items() if k.endswith(paper_pdf.PDF_NAME)}


def test_a_second_build_copies_each_pdf_and_is_byte_identical(project, chrome, capsys):
    first = _build(project, "one")
    assert sorted(chrome["printed"]) == ["a", "b", "c"]
    assert "Printed 3 of 3 paper PDFs (0 from the cache)." in capsys.readouterr().out
    chrome["run"], chrome["printed"] = 2, []  # a reprint would now differ
    second = _build(project, "two")
    assert chrome["printed"] == []  # no Chrome started
    assert "Printed 3 of 3 paper PDFs (3 from the cache)." in capsys.readouterr().out
    assert len(_pdfs(first)) == 3
    assert _files(second) == _files(first)  # the whole site, byte for byte
    assert not list(second.rglob(paper_pdf.PRINT_PAGE))  # no print page is left


def test_a_changed_paper_prints_again_and_its_old_pdf_is_pruned(project, chrome, capsys):
    first = _pdfs(_build(project, "one"))
    (project / "papers" / "b" / "README.md").write_text("# Paper b\n\nNew text.\n")
    chrome["run"], chrome["printed"] = 2, []
    second = _pdfs(_build(project, "two"))
    assert chrome["printed"] == ["b"]
    assert "Printed 3 of 3 paper PDFs (2 from the cache)." in capsys.readouterr().out
    b = "research/b/paper.pdf"
    assert second[b] != first[b] and {k: v for k, v in second.items() if k != b} == {
        k: v for k, v in first.items() if k != b
    }
    kept = sorted((project / "cache").iterdir())
    assert len(kept) == 3 and sorted(p.read_bytes() for p in kept) == sorted(second.values())


def test_a_new_chrome_prints_every_pdf_again(project, chrome):
    _build(project, "one")
    paper_pdf.chrome_version.cache_clear()  # a new build process reads the version again
    chrome["version"], chrome["printed"] = "Google Chrome 141.0", []
    _build(project, "two")
    assert sorted(chrome["printed"]) == ["a", "b", "c"]


def test_the_key_changes_with_the_page_the_module_and_chrome(tmp_path, monkeypatch):
    key = paper_pdf.pdf_key(b"<p>page</p>", "Chrome 1")
    assert len(key) == 64 and key == paper_pdf.pdf_key(b"<p>page</p>", "Chrome 1")
    assert key != paper_pdf.pdf_key(b"<p>page.</p>", "Chrome 1")
    assert key != paper_pdf.pdf_key(b"<p>page</p>", "Chrome 2")
    other = tmp_path / "paper_pdf.py"
    other.write_bytes(Path(paper_pdf.__file__).read_bytes() + b"# a change\n")
    monkeypatch.setattr(paper_pdf, "__file__", str(other))
    assert key != paper_pdf.pdf_key(b"<p>page</p>", "Chrome 1")


def test_with_the_cache_off_every_build_prints_and_keeps_nothing(
    project, chrome, monkeypatch, capsys
):
    monkeypatch.setenv(paper_pdf.PDF_CACHE_ENV, "off")
    _build(project, "one")
    _build(project, "two")
    assert len(chrome["printed"]) == 6 and not (project / "cache").exists()
    assert capsys.readouterr().out.count("Printed 3 of 3 paper PDFs.\n") == 2


def test_a_damaged_kept_pdf_is_printed_again(project, chrome):
    _build(project, "one")
    for kept in (project / "cache").iterdir():
        kept.write_bytes(b"not a pdf")
    chrome["printed"] = []
    out = _build(project, "two")
    assert sorted(chrome["printed"]) == ["a", "b", "c"]
    assert all(pdf.startswith(b"%PDF") for pdf in _pdfs(out).values())
    assert all(p.read_bytes().startswith(b"%PDF") for p in (project / "cache").iterdir())


def test_a_failed_print_is_not_kept(project, chrome, capsys):
    chrome["fail"] = {"b"}
    out = _build(project, "one")
    assert sorted(_pdfs(out)) == ["research/a/paper.pdf", "research/c/paper.pdf"]
    assert "Printed 2 of 3 paper PDFs (0 from the cache). No PDF: b." in capsys.readouterr().out
    assert len(list((project / "cache").iterdir())) == 2


@pytest.mark.parametrize("jobs", ["1", "3"])
def test_one_job_and_several_write_the_same_site(project, chrome, monkeypatch, jobs):
    monkeypatch.setenv(paper_pdf.PDF_CACHE_ENV, "off")
    monkeypatch.setenv(sections.PDF_JOBS_ENV, "1")
    one = _files(_build(project, "one"))
    monkeypatch.setenv(sections.PDF_JOBS_ENV, jobs)
    assert _files(_build(project, "two")) == one


def test_the_pool_prints_in_as_many_threads_as_it_is_given(project, chrome, monkeypatch):
    import threading

    threads = set()
    write_pdf = paper_pdf.write_pdf

    def recorded(*args):
        threads.add(threading.get_ident())
        return write_pdf(*args)

    monkeypatch.setattr(paper_pdf, "write_pdf", recorded)
    monkeypatch.setenv(sections.PDF_JOBS_ENV, "1")
    _build(project, "one")
    assert threads == {threading.get_ident()}  # one job: this thread, no pool
    threads.clear()
    monkeypatch.setenv(sections.PDF_JOBS_ENV, "3")
    _build(project, "two")
    assert threading.get_ident() not in threads and 1 <= len(threads) <= 3
    # The pool's threads ended, so a later fork copies none (parallel.py).
    assert not [t for t in threading.enumerate() if t.name.startswith("ThreadPoolExecutor")]


def test_the_cache_folder_follows_the_setting(monkeypatch, tmp_path):
    monkeypatch.setenv(paper_pdf.PDF_CACHE_ENV, str(tmp_path))
    assert paper_pdf.cache_dir() == tmp_path
    monkeypatch.setenv(paper_pdf.PDF_CACHE_ENV, "off")
    assert paper_pdf.cache_dir() is None
    monkeypatch.delenv(paper_pdf.PDF_CACHE_ENV)
    expected = Path.home() / ".cache" / cfg.config().command / paper_pdf.PDF_CACHE_NAME
    assert paper_pdf.cache_dir() == expected


@pytest.mark.parametrize(
    ("outcome", "version"),
    [
        (SimpleNamespace(stdout=b"Chromium 140.0.1\n"), "Chromium 140.0.1"),
        (SimpleNamespace(stdout=b""), "/bin/chrome"),
        (OSError("gone"), "/bin/chrome"),
        (subprocess.TimeoutExpired("chrome", 30), "/bin/chrome"),
    ],
)
def test_chromes_version_or_its_path(monkeypatch, outcome, version):
    calls = []

    def run(args, **kw):
        calls.append((args, kw))
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome

    monkeypatch.setattr(paper_pdf.subprocess, "run", run)
    paper_pdf.chrome_version.cache_clear()
    try:
        assert paper_pdf.chrome_version("/bin/chrome") == version
        assert paper_pdf.chrome_version("/bin/chrome") == version
    finally:
        paper_pdf.chrome_version.cache_clear()
    assert calls == [(["/bin/chrome", "--version"], {
        "capture_output": True, "timeout": paper_pdf.VERSION_TIMEOUT_S, "check": False,
    })]  # fmt: skip


def test_the_cache_keeps_and_copies_and_counts(tmp_path):
    kept, pdf = paper_pdf.PdfCache(tmp_path / "cache"), tmp_path / "paper.pdf"
    assert kept.fetch("k", pdf) is False and not pdf.exists()  # nothing kept yet
    pdf.write_bytes(b"%PDF-1.4 one")
    kept.store("k", pdf)
    assert (tmp_path / "cache" / "k.pdf").read_bytes() == b"%PDF-1.4 one"
    assert [p.name for p in (tmp_path / "cache").iterdir()] == ["k.pdf"]  # no part file left
    copy = tmp_path / "copy.pdf"
    assert kept.fetch("k", copy) is True and copy.read_bytes() == b"%PDF-1.4 one"
    assert (kept.reused, kept.printed) == (1, 1)


def test_a_cache_that_cannot_be_written_only_counts_the_print(tmp_path):
    (tmp_path / "cache").write_text("a file, not a folder")
    kept, pdf = paper_pdf.PdfCache(tmp_path / "cache"), tmp_path / "paper.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    kept.store("k", pdf)
    assert kept.printed == 1 and kept.prune() == 0
    assert (tmp_path / "cache").read_text() == "a file, not a folder"


def test_a_kept_pdf_that_cannot_be_copied_is_a_miss(tmp_path, monkeypatch):
    kept = paper_pdf.PdfCache(tmp_path)
    (tmp_path / "k.pdf").write_bytes(b"%PDF-1.4")

    def copyfile(src, dst):
        raise FileNotFoundError(src)  # another build pruned it after the check

    monkeypatch.setattr(paper_pdf.shutil, "copyfile", copyfile)
    assert kept.fetch("k", tmp_path / "out.pdf") is False and kept.reused == 0


def test_prune_deletes_only_what_the_build_did_not_use(tmp_path):
    kept = paper_pdf.PdfCache(tmp_path / "cache")
    assert kept.prune() == 0  # no folder yet
    pdf = tmp_path / "paper.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    kept.store("new", pdf)
    (tmp_path / "cache" / "old.pdf").write_bytes(b"%PDF-1.4 old")
    (tmp_path / "cache" / "old.1.2.part").write_bytes(b"left by a stopped build")
    (tmp_path / "cache" / "folder").mkdir()
    assert kept.prune() == 2
    assert sorted(p.name for p in (tmp_path / "cache").iterdir()) == ["folder", "new.pdf"]
    assert paper_pdf.PdfCache(None).prune() == 0
    assert paper_pdf.PdfCache(None).fetch("new", pdf) is False


def test_no_browser_writes_no_pdf(tmp_path):
    kept = paper_pdf.PdfCache(tmp_path)
    assert paper_pdf.write_pdf(None, tmp_path, None, {}, None, kept) is False
    assert (kept.reused, kept.printed) == (0, 0)
