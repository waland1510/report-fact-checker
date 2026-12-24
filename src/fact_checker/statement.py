"""Read a financial statement laid out as text: every amount gets an id, and table rows get columns."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass, field

_NUMBER = r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d{1,3}(?: \d{3})+(?!\S)|\d+(?:\.\d+)?"
_NIL = "-\u2013\u2014"
_CELL = re.compile(rf"(?<!\S)(?:\( ?)?[-\u2212]?(?:{_NUMBER})(?: ?\))?(?!\S)|(?<!\S)[{_NIL}](?!\S)")
_IN_TEXT = re.compile(
    r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d{1,3}(?: \d{3})+(?= ?\$)"
    r"|(?<=\$)\d+(?:\.\d+)?|(?<=\$ )\d+(?:\.\d+)?|\d+(?:\.\d+)?(?= ?[$%])"
)
_YEAR = re.compile(r"(?:19|20)\d\d")
_NOTE = re.compile(r"\s*(?:\d+|note \d+)\s?[.\u2013\u2014-]\s*\D", re.IGNORECASE)
_STOP = re.compile(r"[.;:](?=\s)|\n\s*\n|\f")
_APART = re.compile(r"^[\s$]*$|\s\s\$?$|\s\s\$?\s+$")
_SAME_COLUMN = 4


@dataclass(frozen=True, slots=True)
class Amount:
    id: str
    value: float
    start: int
    end: int
    label: str
    column: str


@dataclass(slots=True)
class Row:
    label: str
    cells: dict[int, Amount]


@dataclass(slots=True)
class Table:
    rows: list[Row] = field(default_factory=list)
    columns: list[int] = field(default_factory=list)


@dataclass(slots=True)
class Statement:
    text: str
    amounts: dict[str, Amount]
    tables: list[Table]

    def hidden(self) -> str:
        """The pages that have amounts, with each amount replaced by its id."""
        parts, at = [], 0
        for a in self.amounts.values():
            parts += [self.text[at : a.start], a.id.rjust(a.end - a.start)]
            at = a.end
        pages = "".join([*parts, self.text[at:]]).split("\f")
        return "\f".join(p for p in pages if re.search(r"\bA\d+\b", p))


@dataclass(slots=True)
class _Line:
    start: int
    text: str
    label: str
    cells: list[re.Match[str]]


def read(text: str) -> Statement:
    blocks = [_without_references(b) for b in _blocks(text)]
    in_tables = {(line.start + c.start(), line.start + c.end()) for b in blocks for line in b for c in line.cells}
    spans = sorted(in_tables | set(_in_text(text, in_tables)))
    ids = {span: f"A{i}" for i, span in enumerate((s for s in spans if re.search(r"\d", text[s[0] : s[1]])), 1)}
    amounts, tables = {}, []
    for block in blocks:
        rows = [line for line in block if line.cells]
        columns = _columns(rows)
        names = _names(block, columns)
        table = Table(columns=columns)
        for line in rows:
            cells = {}
            for column, c in _placed(line, columns):
                span = (line.start + c.start(), line.start + c.end())
                cells[column] = _amount(text, span, ids.get(span, ""), line.label, names[column])
            table.rows.append(Row(line.label, cells))
        tables.append(table)
        amounts |= {a.id: a for row in table.rows for a in row.cells.values() if a.id}
    for span, id_ in ids.items():
        if id_ not in amounts:
            amounts[id_] = _amount(text, span, id_, _sentence(text, span[0]), "")
    return Statement(text, {i: amounts[i] for i in ids.values()}, tables)


def _without_references(block: list[_Line]) -> list[_Line]:
    """Drop a column of note numbers or years of life: small whole numbers in a table of large amounts."""
    rows = [line for line in block if line.cells]
    columns = _columns(rows)
    shown: dict[int, list[str]] = {c: [] for c in columns}
    for line in rows:
        for column, cell in _placed(line, columns):
            shown[column].append(cell[0])
    small = {c for c, cells in shown.items() if all(re.fullmatch(r"\d\d?", x) and x != "0" for x in cells)}
    if small and len(small) < len(columns):
        for line in rows:
            line.cells = [cell for column, cell in _placed(line, columns) if column not in small]
    return block


def _placed(line: _Line, columns: list[int]) -> list[tuple[int, re.Match[str]]]:
    """A long label can push amounts to the right, so a full row is read in order, not by position."""
    if len(line.cells) == len(columns):
        return list(zip(columns, line.cells, strict=True))
    return [(min(columns, key=lambda k: abs(k - _edge(line, c))), c) for c in line.cells]


def _amount(text: str, span: tuple[int, int], id_: str, label: str, column: str) -> Amount:
    raw = text[span[0] : span[1]]
    digits = re.sub(r"[^\d.]", "", raw)
    value = float(digits) if digits else 0.0
    if digits and raw[0] in "(-\u2212":
        value = -value
    first = next((i for i, ch in enumerate(raw) if ch.isdigit()), 0)
    last = max((i for i, ch in enumerate(raw) if ch.isdigit()), default=0)
    return Amount(id_, value, span[0] + first, span[0] + last + 1, label, column)


def _blocks(text: str) -> Iterator[list[_Line]]:
    block: list[_Line] = []
    at, heading = 0, False
    for raw in text.split("\n"):
        line = _parse(at, raw)
        if line.cells and not _is_row(line, block):
            line.cells = []
        years = not line.cells and len(_YEAR.findall(raw)) >= 2 and not re.search(r"[a-z]{3}", raw)
        breaks = "\f" in raw or _NOTE.match(raw) or (years and any(x.cells for x in block) and not heading)
        prose = not line.cells and len(raw.strip()) > 70
        if breaks or prose:
            if any(x.cells for x in block):
                yield block
            block = []
        if raw.strip() and not prose:
            if line.cells and block and not block[-1].cells and re.match(r"[a-z]", line.label):
                line.label = f"{block[-1].label} {line.label}"
            block.append(line)
            heading = not line.cells
        at += len(raw) + 1
    if any(x.cells for x in block):
        yield block


def _is_row(line: _Line, block: list[_Line]) -> bool:
    """Small numbers are amounts only next to others: alone they are page numbers, dates or part of a sentence."""
    if any(re.search(r"\d[, ]\d{3}", c[0]) for c in line.cells):
        return True
    edges = {c.end() for other in block for c in other.cells}
    aligned = any(abs(c.end() - edge) <= _SAME_COLUMN for c in line.cells for edge in edges)
    return bool(line.label) and (aligned or len(line.cells) > 1)


def _parse(at: int, raw: str) -> _Line:
    text = raw.replace("$", " ").replace("\f", " ")
    cells = max(_runs(raw, text), key=lambda run: (sum("," in c[0] for c in run), run[-1].end()), default=[])
    if cells and not text[: cells[0].start()].strip() and _YEAR.fullmatch(cells[0][0]) and len(cells) > 1:
        rest = [c for c in cells[1:] if not _YEAR.fullmatch(c[0])]
        cells = cells[1:] if rest else []
    label = text[: cells[0].start()].strip() if cells else text.strip()
    if all(_YEAR.fullmatch(c[0]) for c in cells):
        cells = []
    return _Line(at, text, re.sub(r"\s+", " ", label), cells)


def _runs(raw: str, text: str) -> Iterator[list[re.Match[str]]]:
    """Numbers side by side, set apart from the words before them and, in a bilingual table, after them."""
    run: list[re.Match[str]] = []
    for match in [*_CELL.finditer(text), None]:
        if run and (match is None or text[run[-1].end() : match.start()].strip()):
            while run and not _APART.search(raw[: run[0].start()]):
                run.pop(0)
            after = text[run[-1].end() :] if run else ""
            if run and (not after.strip() or (after.startswith("  ") and len(run) > 1)):
                yield run
            run = []
        if match:
            run.append(match)


def _columns(rows: list[_Line]) -> list[int]:
    clusters: list[list[int]] = []
    for edge in sorted(_edge(line, c) for line in rows for c in line.cells):
        if clusters and edge - clusters[-1][-1] <= _SAME_COLUMN:
            clusters[-1].append(edge)
        else:
            clusters.append([edge])
    widest = max((len(line.cells) for line in rows), default=0)
    shared = [c for c in clusters if len(c) > 1]
    return [round(sum(c) / len(c)) for c in (shared if len(shared) >= widest else clusters)]


def _edge(line: _Line, cell: re.Match[str]) -> int:
    return len(line.text[: cell.end()].rstrip(" )"))


def _names(block: list[_Line], columns: list[int]) -> dict[int, str]:
    names: dict[int, list[str]] = {c: [] for c in columns}
    for line in block:
        if line.cells:
            break
        chunks = list(re.finditer(r"\S+(?: \S+)*", line.text))
        if len(chunks) < 2 and not (len(columns) == 1 and _YEAR.fullmatch(line.label)):
            continue
        for column in columns:
            near = min(chunks, key=lambda m: max(m.start() - column, column - m.end(), 0) or abs(m.end() - column) / 99)
            if max(near.start() - column, column - near.end()) <= 2 * _SAME_COLUMN:
                names[column].append(near[0])
    return {c: " ".join(n) for c, n in names.items()}


def _in_text(text: str, taken: set[tuple[int, int]]) -> Iterator[tuple[int, int]]:
    for match in _IN_TEXT.finditer(text):
        if not any(s <= match.start() < e for s, e in taken):
            yield match.span()


def _sentence(text: str, at: int) -> str:
    starts = [m.end() for m in _STOP.finditer(text, max(0, at - 400), at)]
    stop = _STOP.search(text, at)
    sentence = text[starts[-1] if starts else max(0, at - 400) : stop.start() if stop else len(text)]
    return re.sub(r"\s+", " ", sentence).strip()
