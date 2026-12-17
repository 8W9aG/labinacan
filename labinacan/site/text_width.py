"""How wide a line of text is in the reader's system font, and lines that fit a width (#22).

The site's sans text is set in the reader's system font (:data:`labinacan.site.css.FONTS`),
so the build can't know its exact width. Each table here gives a character's widest advance
in the fonts that the stack gives on common systems, rounded up to 0.02 em: San Francisco,
Segoe UI (measured as Selawik, its metric twin), Arial, Roboto, Noto Sans, Inter, Ubuntu and
Cantarell. A line that fits by its table then fits in each of them. DejaVu Sans is
about 7% wider in bold, so there a full line runs into a card's padding.
"""

from __future__ import annotations

import re
import unicodedata

# Characters by their advance in hundredths of an em.
_BOLD = {
    28: " ", 30: "ij", 32: "l", 36: "!',.:;‘’", 40: "I", 44: "()[\\]", 46: "/t", 48: "r{}",
    50: "f", 56: "`|“”", 58: '"s', 60: "*-cvx", 62: "?Jaekyz", 64: "L_–", 66: "bghnpqu",
    68: "$Tdo", 70: "#F", 72: "+012356789<=>E~", 74: "PY^", 76: "4ASXZ", 78: "BKV", 80: "CR",
    86: "&GU", 88: "DH", 90: "N", 92: "OQ", 96: "w", 98: "m", 100: "M—", 102: "…", 104: "%@",
    118: "W",
}  # fmt: skip
_ITALIC = {
    26: "ij", 28: "l", 30: " ',.:", 32: "!;‘’", 36: "I", 40: "()[\\]frt", 42: "/", 44: "{}",
    48: '"', 50: "“”", 54: "s", 56: "?`kxz|", 58: "JL_cevy", 60: "*-hnu", 62: "Fabdgopq",
    64: "012356789", 66: "$4T–", 68: "EPSYZ", 70: "#+<=>ABKVX~", 74: "CR^", 78: "GU",
    80: "DH", 82: "&Nw", 84: "OQ", 88: "m", 92: "M", 100: "%…", 102: "—", 104: "@", 106: "W",
}  # fmt: skip
BOLD = {char: width / 100 for width, chars in _BOLD.items() for char in chars}
ITALIC = {char: width / 100 for width, chars in _ITALIC.items() for char in chars}
OTHER = 1.2  # ems for a character in no table, such as a Chinese one
_PIECE = re.compile(r"[^-–—]*[-–—]+|[^-–—]+")  # a word's parts, each with the dash that ends it


def text_width(text: str, size: float, advances: dict[str, float] = BOLD) -> float:
    """The most that ``text`` takes on one line, in the units of ``size``.

    An accented letter counts as its base letter.

    Args:
        text: The line.
        size: The font's size.
        advances: The face's table, :data:`BOLD` or :data:`ITALIC`.

    Returns:
        The sum of the characters' advances.

    Examples:
        >>> round(text_width("Wé", 10), 1), round(text_width("漢", 10), 1)
        (18.0, 12.0)
    """
    chars = (c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    return size * sum(advances.get(c, OTHER) for c in chars)


def cut(text: str, width: float, size: float, advances: dict[str, float] = BOLD) -> str:
    """``text`` cut at a word, with "…" at its end, so that it fits ``width``.

    The first word stays, even when it doesn't fit on its own.

    Examples:
        >>> cut("The cross-section of returns, again", 130, 10)
        'The cross-section of…'
    """
    words = text.split()
    while True:
        line = " ".join(words).rstrip(" ,.:;-–—") + "…"
        if len(words) < 2 or text_width(line, size, advances) <= width:
            return line
        words.pop()


def wrap(text: str, width: float, size: float, most: int) -> tuple[str, ...]:
    """``text`` in bold lines that fit ``width``, at most ``most`` of them.

    A word wider than a line breaks after its dashes. A part with no dash that is still
    wider has a line of its own, for the caller to set smaller. When the text needs more
    lines, the last one is :func:`cut`.

    Args:
        text: The text.
        width: The width of a line.
        size: The font's size.
        most: The most lines.

    Returns:
        The lines.

    Examples:
        >>> wrap("Returns and the cross-section", 80, 10, 3)
        ('Returns and', 'the', 'cross-section')
        >>> wrap("Returns and the cross-section", 80, 10, 2)
        ('Returns and', 'the…')
    """
    lines: list[str] = []
    for word in text.split():
        whole = text_width(word, size) <= width
        for i, piece in enumerate([word] if whole else _PIECE.findall(word)):
            longer = f"{lines[-1]}{'' if i else ' '}{piece}" if lines else piece
            if lines and text_width(longer, size) <= width:
                lines[-1] = longer
            else:
                lines.append(piece)
    if len(lines) > most:
        lines[most - 1 :] = [cut(lines[most - 1], width, size)]
    return tuple(lines)
