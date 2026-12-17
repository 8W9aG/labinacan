"""A PDF of each paper, laid out like a conference paper (issue #3140).

The build writes a print page for the paper (``templates/paper_print.html``), with a
stylesheet in the style of a NeurIPS paper. Headless Chrome prints it to ``paper.pdf``
beside the paper's page, and the print page is then deleted. Chrome reads the figures'
CSS (their colour variables and the transforms of moving marks) as the site does. With
reduced motion forced on, each animated figure prints its resting frame.

A machine with no Chrome builds no PDFs, and the paper pages then show no PDF link.

Printing is the slowest part of a build, so each PDF is kept in a cache folder by a key
(open-familyoffice#3339). The key is a hash of the print page, which holds the figures and
the fonts, of this module's source, and of Chrome's version. A later build with the same
key copies the kept file and doesn't start Chrome. The key holds no clock, so the same
inputs give the same file.
"""

from __future__ import annotations

import base64
import hashlib
import os
import re
import shutil
import subprocess
import threading
from contextlib import suppress
from functools import cache
from pathlib import Path

from labinacan.cache import cache_root
from labinacan.config import config, env

CHROME_ENV = env("CHROME")
# Moves the PDF cache, or turns it off with "off", "0", "false" or "" (labinacan.cache).
PDF_CACHE_ENV = env("PDF_CACHE")
PDF_CACHE_NAME = "paper-pdf"  # the cache's folder in the project's cache folder
# Where Chrome or Chromium usually is: macOS, then Linux (GitHub's runners have google-chrome).
CHROME_PATHS = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
)
CHROME_NAMES = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser")
FONTS = Path(__file__).parent / "fonts"  # CMU, the Computer Modern Unicode fonts (#4307)
# Each face of the print page: (family, weight, style, file in FONTS).
FONT_FACES = (
    ("CMU Serif", 400, "normal", "cmu-serif-500-roman.woff2"),
    ("CMU Serif", 400, "italic", "cmu-serif-500-italic.woff2"),
    ("CMU Serif", 700, "normal", "cmu-serif-700-roman.woff2"),
    ("CMU Serif", 700, "italic", "cmu-serif-700-italic.woff2"),
    ("CMU Typewriter Text", 400, "normal", "cmu-typewriter-text-500-roman.woff2"),
)
# Computer Modern's maths face, for the symbols that CMU's text faces lack (≈, ↔, ′).
MATH_FACE = ("Latin Modern Math", 400, "normal", "latinmodern-math.otf")
# Maths symbols: arrows, operators, primes and technical signs. A figure with one gets
# the maths face too. It is large, so a figure without one doesn't.
_MATH = re.compile("[\u2032-\u2037\u2190-\u23ff\u27c0-\u27ff\u2900-\u2aff]")
# Superscript digits and signs, which no Computer Modern face has. LaTeX raises the
# plain characters, and so does the print page.
_SUPER = "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻"
_PLAIN = "0123456789+−"
_SUPERS = re.compile(f"[{_SUPER}]+")
PRINT_PAGE = "paper-print.html"
PDF_NAME = "paper.pdf"
TIMEOUT_S = 120
ATTEMPTS = 2  # one print and one retry (#6723)
VERSION_TIMEOUT_S = 30


def cache_dir() -> Path | None:
    """The PDF cache's folder: ``$<PREFIX>_PDF_CACHE``, else ``~/.cache/<command>/paper-pdf``.

    ``~/.cache/<command>`` is the folder that ``make -s cache-dir`` prints, which the deploy
    restores and saves. Returns ``None`` when the variable turns the cache off.
    """
    return cache_root(PDF_CACHE_ENV, PDF_CACHE_NAME, Path.home() / ".cache" / config().command)


@cache
def chrome_version(browser: str) -> str:
    """Chrome's version line, for the cache key. ``browser`` itself when Chrome gives none."""
    try:
        done = subprocess.run([browser, "--version"], capture_output=True,
                              timeout=VERSION_TIMEOUT_S, check=False)  # fmt: skip
    except (OSError, subprocess.TimeoutExpired):
        return browser
    return done.stdout.decode("utf-8", "replace").strip() or browser


def pdf_key(page: bytes, version: str) -> str:
    """The cache key of a PDF: a hash of its print page, of this module and of Chrome's version.

    The print page holds the paper, its figures and its fonts. This module's source holds
    Chrome's arguments and the way the page is made.
    """
    digest = hashlib.sha256()
    for part in (page, Path(__file__).read_bytes(), version.encode("utf-8")):
        digest.update(hashlib.sha256(part).digest())
    return digest.hexdigest()


class PdfCache:
    """The PDFs of earlier builds, as ``<key>.pdf`` files in ``folder``.

    One build uses one cache from several threads. It counts what it copied and what it
    printed. :meth:`prune` then deletes each file that the build did not use, so the folder
    holds only the PDFs of the newest build.
    """

    def __init__(self, folder: Path | None) -> None:
        self.folder = folder
        self.reused = 0  # PDFs copied from the cache
        self.printed = 0  # PDFs printed by Chrome
        self._used: set[str] = set()
        self._lock = threading.Lock()

    def fetch(self, key: str, pdf: Path) -> bool:
        """Copy the PDF kept for ``key`` to ``pdf``. False when there is none, or it is damaged."""
        if self.folder is None:
            return False
        kept = self.folder / f"{key}.pdf"
        try:
            if not is_pdf(kept):
                return False
            shutil.copyfile(kept, pdf)
        except OSError:  # another build pruned it after the check: print it instead
            return False
        with self._lock:
            self._used.add(kept.name)
            self.reused += 1
        return True

    def store(self, key: str, pdf: Path) -> None:
        """Keep a copy of the printed ``pdf`` for ``key``, and count the print.

        The copy goes to a temporary name first, so a stopped build leaves no half file.
        A failed copy only means a print the next time.
        """
        with self._lock:
            self.printed += 1
        if self.folder is None:
            return
        kept = self.folder / f"{key}.pdf"
        part = self.folder / f"{key}.{os.getpid()}.{threading.get_ident()}.part"
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(pdf, part)
            os.replace(part, kept)
        except OSError:
            with suppress(OSError):  # the folder itself may be what failed
                part.unlink(missing_ok=True)
            return
        with self._lock:
            self._used.add(kept.name)

    def prune(self) -> int:
        """Delete each file in the folder that this build did not use. Returns their number."""
        if self.folder is None or not self.folder.is_dir():
            return 0
        gone = 0
        for path in self.folder.iterdir():
            if path.is_file() and path.name not in self._used:
                path.unlink(missing_ok=True)
                gone += 1
        return gone


def chrome() -> str | None:
    """The Chrome to print with: :data:`CHROME_ENV`, else a usual path, else None."""
    if named := os.environ.get(CHROME_ENV, "").strip():
        return named if Path(named).exists() or shutil.which(named) else None
    for path in CHROME_PATHS:
        if Path(path).exists():
            return path
    return next((found for name in CHROME_NAMES if (found := shutil.which(name))), None)


def is_pdf(pdf: Path) -> bool:
    """True when ``pdf`` exists and starts with the PDF signature."""
    return pdf.exists() and pdf.read_bytes()[:4] == b"%PDF"


def print_attempt(page: Path, pdf: Path, browser: str) -> str | None:
    """Print ``page`` to ``pdf`` with headless Chrome one time.

    Returns:
        None when Chrome wrote a PDF. Otherwise the reason that it did not, for the log:
        a timeout, an error that stopped Chrome from starting, or no PDF with Chrome's exit
        code and the last line of its standard error.
    """
    args = [
        browser, "--headless=new", "--disable-gpu", "--hide-scrollbars",
        "--force-prefers-reduced-motion", "--no-pdf-header-footer",
        f"--print-to-pdf={pdf.resolve()}", page.resolve().as_uri(),
    ]  # fmt: skip
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        args.insert(1, "--no-sandbox")  # Chrome refuses to sandbox as root, as in a container
    try:
        done = subprocess.run(args, capture_output=True, timeout=TIMEOUT_S, check=False)
    except subprocess.TimeoutExpired:
        return f"timed out after {TIMEOUT_S} s"
    except OSError as error:
        return f"Chrome failed to start: {error}"
    if is_pdf(pdf):
        return None
    lines = done.stderr.decode("utf-8", "replace").strip().splitlines()
    return f"no PDF (Chrome exit code {done.returncode}: {lines[-1] if lines else 'no output'})"


def print_pdf(page: Path, pdf: Path, browser: str) -> bool:
    """Print ``page`` to ``pdf`` with headless Chrome. True when the PDF was written.

    Chrome can fail for a moment on a busy machine, so a failed print is tried again, up
    to :data:`ATTEMPTS` times in total. Each failure prints one line that names the
    paper's folder and the reason (#6723). After the last
    failure, a ``pdf`` that is not a PDF is deleted, so that no damaged file is published.
    """
    for attempt in range(1, ATTEMPTS + 1):
        reason = print_attempt(page, pdf, browser)
        if reason is None:
            return True
        then = "trying again" if attempt < ATTEMPTS else "the paper gets no PDF"
        print(f"PDF of {page.parent.name}: attempt {attempt} of {ATTEMPTS}: {reason}; {then}.")
    pdf.unlink(missing_ok=True)  # is_pdf was false, so this is no PDF
    return False


@cache
def font_faces(math: bool = True) -> str:
    """The ``@font-face`` rules of the print page, each font a ``data:`` URI.

    The print page then depends on no system font, and Chrome needs no file access from it.
    ``math`` adds :data:`MATH_FACE`.
    """
    rules = []
    for family, weight, style, name in (*FONT_FACES, *([MATH_FACE] if math else [])):
        kind = "woff2" if name.endswith(".woff2") else "opentype"
        mime = "font/woff2" if kind == "woff2" else "font/otf"
        data = base64.b64encode((FONTS / name).read_bytes()).decode("ascii")
        rules.append(f'@font-face {{ font-family: "{family}"; font-weight: {weight}; '
                     f"font-style: {style}; src: url(data:{mime};base64,{data}) "
                     f'format("{kind}"); }}')  # fmt: skip
    return "\n".join(rules)


def _plain(raised: str) -> str:
    return raised.translate(str.maketrans(_SUPER, _PLAIN))


def raise_superscripts(text: str, svg: bool = False) -> str:
    """``text`` with each run of superscript characters as raised plain ones.

    HTML gets ``<sup>``. An SVG figure gets a raised, smaller ``<tspan>``. Only text
    between tags changes, so an attribute keeps its characters.
    """
    tag = '<tspan baseline-shift="super" font-size="70%">{}</tspan>' if svg else "<sup>{}</sup>"

    def text_node(node: re.Match) -> str:  # never an attribute, where a tag would break it
        return _SUPERS.sub(lambda m: tag.format(_plain(m.group(0))), node.group(0))

    return re.sub(r">[^<>]*<", text_node, text)


_FIGURE = re.compile(r'(<img\b[^>]*\bsrc=")(media/[^"]+\.svg)(")')
_SVG_OPEN = re.compile(r"<svg\b[^>]*>")
# The figures' own fonts are system faces. In the PDF, their text is set in CMU too.
FIGURE_FONTS = (
    'text, tspan { font-family: "CMU Serif", "Latin Modern Math", serif !important; }\n'
    '[font-family*="monospace"], [style*="monospace"] '
    '{ font-family: "CMU Typewriter Text", "Latin Modern Math", monospace !important; }'
)


def print_svg(svg: str) -> str:
    """``svg`` with the CMU fonts embedded and its text set in them, for the PDF.

    A figure is an image, and an SVG image loads no file. So the fonts go in as ``data:``
    URIs, in a style element right after the opening ``<svg>`` tag.
    """
    found = _SVG_OPEN.search(svg)
    if found is None:
        return svg
    style = f"<style>{font_faces(math=bool(_MATH.search(svg)))}\n{FIGURE_FONTS}</style>"
    return svg[: found.end()] + style + raise_superscripts(svg[found.end() :], svg=True)


def print_body(body: str, folder: Path) -> str:
    """The paper's HTML with each SVG figure as a ``data:`` URI of its :func:`print_svg`."""

    def inline(match: re.Match) -> str:
        path = folder / match.group(2)
        if not path.exists():
            return match.group(0)
        svg = print_svg(path.read_text(encoding="utf-8"))
        data = base64.b64encode(svg.encode("utf-8")).decode("ascii")
        return f"{match.group(1)}data:image/svg+xml;base64,{data}{match.group(3)}"

    # U+FFFD, the replacement character of an undecodable token, is in no Computer Modern
    # face. The PDF names it instead, as code would.
    return raise_superscripts(_FIGURE.sub(inline, body)).replace("\ufffd", "\\ufffd")


def write_pdf(
    env, folder: Path, paper, common: dict, browser: str | None, pdfs: PdfCache | None = None
) -> bool:
    """Write ``paper.pdf`` in ``folder``, the paper's built folder. True when it was written.

    ``env`` is the site's Jinja environment and ``common`` its site-wide context. With
    ``pdfs``, a PDF kept for the same print page is copied, and Chrome is not started. A
    new print is kept there for the next build. Several threads can call this at once,
    each for its own paper.
    """
    if browser is None:
        return False
    page = folder / PRINT_PAGE
    template = env.get_template("paper_print.html")
    body = print_body(paper.body, folder)
    html = template.render(**common, paper=paper, body=body, font_faces=font_faces())
    pdf = folder / PDF_NAME
    key = pdf_key(html.encode("utf-8"), chrome_version(browser)) if pdfs is not None else ""
    if pdfs is not None and pdfs.fetch(key, pdf):
        return True
    page.write_text(html, encoding="utf-8")
    try:
        printed = print_pdf(page, pdf, browser)
    finally:
        page.unlink(missing_ok=True)
    if printed and pdfs is not None:
        pdfs.store(key, pdf)
    return printed
