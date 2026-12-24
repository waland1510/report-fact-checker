"""Turn a PDF into text that keeps its columns, so that amounts line up as they do on the page."""

from __future__ import annotations

import re
from pathlib import Path

_CHARACTER = 4.6
_AMOUNT = re.compile(r"[($]*[\d,.]+[)$]*|[-\u2013\u2014$)(]")


def to_text(path: Path) -> str:
    try:
        import pdfplumber
    except ImportError as error:
        raise RuntimeError('reading a PDF needs pdfplumber: pip install -e ".[pdf]"') from error
    with pdfplumber.open(path) as pdf:
        return "\n\f\n".join(_page(page.extract_words(x_tolerance=2.5, y_tolerance=2)) for page in pdf.pages)


def _page(words: list[dict]) -> str:
    lines: list[list[dict]] = []
    for word in sorted(words, key=lambda w: (w["bottom"], w["x0"])):
        if lines and abs(lines[-1][0]["bottom"] - word["bottom"]) < 3:
            lines[-1].append(word)
        else:
            lines.append([word])
    return "\n".join(_line(sorted(line, key=lambda w: w["x0"])) for line in lines)


def _line(words: list[dict]) -> str:
    text, last = "", float("-inf")
    for word in words:
        amount = _AMOUNT.fullmatch(word["text"])
        at = round(word["x1"] / _CHARACTER) - len(word["text"]) if amount else round(word["x0"] / _CHARACTER)
        gap = word["x0"] - last
        text += " " * (0 if gap < 1 else 1 if gap < 6 else max(at - len(text), 3 if text else 0)) + word["text"]
        last = word["x1"]
    return text
