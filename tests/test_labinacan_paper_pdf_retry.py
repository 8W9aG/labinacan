"""A failed PDF print says why, and is tried again (labinacan.site.paper_pdf, #6723)."""

import subprocess
from types import SimpleNamespace

import pytest

from labinacan.site import paper_pdf


def _paths(tmp_path):
    folder = tmp_path / "research" / "my-paper"
    folder.mkdir(parents=True)
    return folder / paper_pdf.PRINT_PAGE, folder / paper_pdf.PDF_NAME


def _chrome(monkeypatch, *outcomes):
    """Make ``subprocess.run`` act out ``outcomes`` in order. Returns the list of calls.

    An outcome is an exception to raise, or ``(bytes written to the PDF or None, exit code,
    standard error)``.
    """
    calls, queue = [], list(outcomes)

    def run(args, **kw):
        calls.append((args, kw))
        outcome = queue.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        written, code, stderr = outcome
        if written is not None:
            out = next(a.split("=", 1)[1] for a in args if a.startswith("--print-to-pdf="))
            with open(out, "wb") as handle:
                handle.write(written)
        return SimpleNamespace(returncode=code, stderr=stderr)

    monkeypatch.setattr(paper_pdf.subprocess, "run", run)
    return calls


TIMEOUT = subprocess.TimeoutExpired("chrome", paper_pdf.TIMEOUT_S)


def test_one_attempt_reports_none_for_a_pdf(tmp_path, monkeypatch):
    page, pdf = _paths(tmp_path)
    calls = _chrome(monkeypatch, (b"%PDF-1.4", 0, b""))
    assert paper_pdf.print_attempt(page, pdf, "chrome") is None
    args, kw = calls[0]
    assert args[0] == "chrome" and f"--print-to-pdf={pdf.resolve()}" in args
    assert kw == {"capture_output": True, "timeout": paper_pdf.TIMEOUT_S, "check": False}


@pytest.mark.parametrize(
    ("outcome", "reason"),
    [
        (TIMEOUT, f"timed out after {paper_pdf.TIMEOUT_S} s"),
        (OSError("no such file"), "Chrome failed to start: no such file"),
        ((b"<html>", 0, b""), "no PDF (Chrome exit code 0: no output)"),
        ((None, 1, b"first\nlast line\n"), "no PDF (Chrome exit code 1: last line)"),
        ((None, -9, b"\xff bad bytes"), "no PDF (Chrome exit code -9: � bad bytes)"),
    ],
)
def test_one_attempt_gives_the_reason_of_a_failure(tmp_path, monkeypatch, outcome, reason):
    page, pdf = _paths(tmp_path)
    _chrome(monkeypatch, outcome)
    assert paper_pdf.print_attempt(page, pdf, "chrome") == reason


def test_a_timeout_is_tried_again_and_the_retry_prints(tmp_path, monkeypatch, capsys):
    page, pdf = _paths(tmp_path)
    calls = _chrome(monkeypatch, TIMEOUT, (b"%PDF-1.4", 0, b""))
    assert paper_pdf.print_pdf(page, pdf, "chrome") is True
    assert len(calls) == 2 and pdf.read_bytes() == b"%PDF-1.4"
    assert capsys.readouterr().out == (
        f"PDF of my-paper: attempt 1 of 2: timed out after {paper_pdf.TIMEOUT_S} s; trying again.\n"
    )


def test_a_first_print_that_works_prints_nothing(tmp_path, monkeypatch, capsys):
    page, pdf = _paths(tmp_path)
    calls = _chrome(monkeypatch, (b"%PDF-1.4", 0, b""))
    assert paper_pdf.print_pdf(page, pdf, "chrome") is True
    assert len(calls) == 1 and capsys.readouterr().out == ""


def test_two_failures_give_no_pdf_and_delete_the_bad_file(tmp_path, monkeypatch, capsys):
    page, pdf = _paths(tmp_path)
    calls = _chrome(monkeypatch, TIMEOUT, (b"<html>", 0, b"crashed"))
    assert paper_pdf.print_pdf(page, pdf, "chrome") is False
    assert len(calls) == paper_pdf.ATTEMPTS == 2
    assert not pdf.exists()  # no damaged paper.pdf is published
    assert capsys.readouterr().out.splitlines() == [
        f"PDF of my-paper: attempt 1 of 2: timed out after {paper_pdf.TIMEOUT_S} s; trying again.",
        "PDF of my-paper: attempt 2 of 2: no PDF (Chrome exit code 0: crashed); "
        "the paper gets no PDF.",
    ]


def test_two_failures_with_no_file_give_no_pdf(tmp_path, monkeypatch):
    page, pdf = _paths(tmp_path)
    _chrome(monkeypatch, OSError("gone"), OSError("gone"))
    assert paper_pdf.print_pdf(page, pdf, "chrome") is False
    assert not pdf.exists()


def test_is_pdf_reads_the_signature(tmp_path):
    pdf = tmp_path / "x.pdf"
    assert not paper_pdf.is_pdf(pdf)
    pdf.write_bytes(b"%PDF")
    assert paper_pdf.is_pdf(pdf)
    pdf.write_bytes(b"%PD")
    assert not paper_pdf.is_pdf(pdf)
