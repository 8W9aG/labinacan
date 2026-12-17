"""Build the site's stylesheet once, with Tailwind's standalone CLI (issue #3282).

The pages used Tailwind's Play CDN: 451 KB of JavaScript on every page. It generated the
CSS in the browser from the whole page. This module generates the same CSS at build time
instead. It writes one minified file, :data:`STYLESHEET`, under the site, and
``base.html`` links it.

The built pages are about 1 GB, too much for the CLI to scan. So :func:`candidates`
reads each page's class attributes and scripts, where class names are. The CLI scans only
the unique words found there.

The CLI is a single binary at :data:`VERSION`, the same version that the CDN served. No
Node is needed. It is downloaded once to the project's cache folder and checked against the
release's SHA-256.

The project gives the colours to add to Tailwind's theme, as ``{name: hex}`` (#6628).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import re
import subprocess
import tempfile
import urllib.request
from pathlib import Path

from labinacan import config as project

VERSION = "3.4.16"
STYLESHEET = "assets/site.css"
COLUMN_REM = 60
"""The width of the site's one content column, in rem (#5726). Prose, captions, figures,
tables and maps all fit in it, so a section has one right edge. Tailwind's ``max-w-column``
is this width, and ``max-w-page`` adds the page's 1rem gutter on each side (``px-4``)."""
"""The stylesheet's path under the site, which ``base.html`` links."""

# From the release's sha256sums.txt.
BINARIES = {
    ("Linux", "x86_64"): (
        "tailwindcss-linux-x64",
        "33f254b54c8754f16efbe2be1de38ca25192630dc36f164595a770d4bbf4d893",
    ),
    ("Linux", "aarch64"): (
        "tailwindcss-linux-arm64",
        "1e6746bba6f3d34d7550889a1a009ab90ee3794a5ebce60ed10688ad10680a87",
    ),
    ("Darwin", "arm64"): (
        "tailwindcss-macos-arm64",
        "01751c6019c1b4bf787d2e0b1f221bef1bcc010cef55313fc0691f3b6a3b676f",
    ),
    ("Darwin", "x86_64"): (
        "tailwindcss-macos-x64",
        "220962a6f371fc31605f89569ad647309cbd83471cd8c29b83f235a501c39dce",
    ),
}
FONTS = {
    "sans": ["ui-sans-serif", "system-ui", "-apple-system", "Segoe UI", "sans-serif"],
    "mono": ["ui-monospace", "SFMono-Regular", "Menlo", "monospace"],
}


# Two patterns, not one with two alternatives: a pattern that starts with a fixed text
# finds it fast, and a case-insensitive alternative made the whole scan slow (#13791).
ATTRIBUTE = re.compile(r'class="([^"]*)"')
# Any case, and anything between "</script" and ">": a missed script would miss its classes.
SCRIPT = re.compile(r"<script\b[^>]*>(.*?)</script\b[^>]*>", re.S | re.I)
WORD = re.compile(r"[^\s\"'`<>=]+")


def candidates(site: Path) -> set[str]:
    """The words in the class attributes and scripts of every page and script under ``site``.

    These hold every class name a page uses, including those that a script adds. Most class
    attributes are the same on many pages. So the scan first collects each different text
    once, then splits each text into words once.
    """
    texts: set[str] = set()
    for path in site.rglob("*.html"):
        page = path.read_text(encoding="utf-8", errors="replace")
        texts.update(ATTRIBUTE.findall(page))
        texts.update(SCRIPT.findall(page))
    for path in site.rglob("*.js"):
        texts.add(path.read_text(encoding="utf-8", errors="replace"))
    found: set[str] = set()
    for text in texts:
        found.update(WORD.findall(text))
    return found


PLUGINS = ["@tailwindcss/typography"]
"""The Tailwind plugins that the config loads. The standalone CLI includes them, so no Node
is needed. The typography plugin gives the ``prose`` classes, which style each page's
Markdown. The Play CDN loaded it, and without it a ``prose`` block has no styles
(8W9aG/open-familyoffice#3297)."""


def config(content: list[str], colours: dict[str, str]) -> str:
    """The Tailwind config: the site's colours and fonts, the files to scan and the plugins.

    Args:
        content: The files that Tailwind scans for class names.
        colours: The project's colours, as ``{name: hex}``.

    Returns:
        The config, as a JavaScript module.

    Examples:
        >>> '"brand-700": "#047857"' in config([], {"brand-700": "#047857"})
        True
        >>> 'require("@tailwindcss/typography")' in config([], {})
        True
    """
    widths = {"column": f"{COLUMN_REM}rem", "page": f"{COLUMN_REM + 2}rem"}
    extend = {"colors": colours, "fontFamily": FONTS, "maxWidth": widths}
    theme = {"extend": extend}
    # JSON can't hold a require() call: a marker takes its place, then the call replaces it.
    marker = "@@plugins@@"
    body = json.dumps({"content": content, "theme": theme, "plugins": marker}, indent=1)
    plugins = "[" + ", ".join(f"require({json.dumps(name)})" for name in PLUGINS) + "]"
    return "module.exports = " + body.replace(json.dumps(marker), plugins) + ";\n"


def binary(cache: Path, system: tuple[str, str] | None = None) -> Path:
    """The Tailwind CLI for this machine: from ``cache``, else downloaded and checked."""
    system = system or (platform.system(), platform.machine())
    if system not in BINARIES:
        raise SystemExit(f"no Tailwind CLI for {system[0]} {system[1]}")
    name, sha = BINARIES[system]
    path = cache / f"{name}-{VERSION}"
    if not path.is_file():
        cache.mkdir(parents=True, exist_ok=True)
        url = f"https://github.com/tailwindlabs/tailwindcss/releases/download/v{VERSION}/{name}"
        with urllib.request.urlopen(url, timeout=300) as response:  # noqa: S310
            path.write_bytes(response.read())
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != sha:
        path.unlink()
        raise SystemExit(f"{name} {VERSION} has SHA-256 {digest}, not {sha}")
    path.chmod(0o755)
    return path


def build(site: Path, cache: Path, colours: dict[str, str]) -> Path:
    """Write :data:`STYLESHEET` under ``site`` from the classes its pages use.

    Args:
        site: The built site.
        cache: The folder that keeps the Tailwind CLI.
        colours: The project's colours, as ``{name: hex}``.

    Returns:
        The stylesheet's path.
    """
    site = site.resolve()
    out = site / STYLESHEET
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        conf, source = Path(tmp) / "tailwind.config.js", Path(tmp) / "input.css"
        words = Path(tmp) / "classes.txt"
        words.write_bytes(" ".join(sorted(candidates(site))).encode())  # UTF-8 on any locale
        conf.write_bytes(config([str(words)], colours).encode())
        source.write_text("@tailwind base;\n@tailwind components;\n@tailwind utilities;\n")
        args = ["-c", str(conf), "-i", str(source), "-o", str(out), "--minify"]
        subprocess.run([str(binary(cache)), *args], check=True, capture_output=True)
    return out


def main(colours: dict[str, str], cache: Path) -> None:
    """Build the stylesheet of the site at ``--site``, from the command line's arguments.

    Args:
        colours: The project's colours, as ``{name: hex}``.
        cache: The default folder for the Tailwind CLI, which ``--cache`` changes.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--site", type=Path, default=Path("dist"))
    parser.add_argument("--cache", type=Path, default=cache)
    args = parser.parse_args()
    out = build(args.site, args.cache, colours)
    print(f"Wrote {out} ({out.stat().st_size:,} bytes)")


def accent_colours() -> dict[str, str]:
    """The project's accent shades as Tailwind colours, ``brand-<shade>`` (#6631).

    A project with no build of its own (``labinacan/site/build.py``) gets its stylesheet's
    colours from here, so it needs no palette module.

    Returns:
        ``{"brand-400": hex, ...}``, from ``[tool.labinacan.brand] accent``, or ``{}``.

    Examples:
        >>> all(name.startswith("brand-") for name in accent_colours())
        True
    """
    brand = project.config().brand
    return {
        f"brand-{shade}": hex_colour
        for shade, hex_colour in (brand.accent if brand else {}).items()
    }


if __name__ == "__main__":
    main(accent_colours(), Path.home() / ".cache" / project.config().command / "tailwind")
