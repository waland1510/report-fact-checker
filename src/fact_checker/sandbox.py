"""Runs one model-written SELECT over the catalog and returns the single value it must produce."""

from __future__ import annotations

import re
import threading
from dataclasses import dataclass, field
from decimal import Decimal
from difflib import SequenceMatcher
from statistics import stdev
from typing import Any

import duckdb
import sqlglot
from sqlglot import exp
from sqlglot.optimizer.scope import Scope, traverse_scope

from .catalog import Catalog, Names, Table

_FORBIDDEN_FUNCTIONS = {
    "getenv",
    "glob",
    "read_blob",
    "read_csv",
    "read_csv_auto",
    "read_json",
    "read_json_auto",
    "read_parquet",
    "read_text",
    "sniff_csv",
}
_SLICES = 10
_STANDARD_ERRORS = 3
_AVERAGES = (exp.Avg, exp.Median, exp.Quantile, exp.PercentileCont)


class UnusableQueryError(ValueError):
    """The query cannot settle a figure. The message goes back to the model, so it must not reveal the figure."""


@dataclass(frozen=True, slots=True)
class Value:
    raw: Any
    from_sample: bool
    margin: float | None = 0.0


@dataclass(slots=True)
class Sandbox:
    con: duckdb.DuckDBPyConnection
    catalog: Catalog
    names: Names = field(default_factory=dict)
    timeout_s: float = 10.0
    when_published: Sandbox | None = None

    def value(self, sql: str) -> Value:
        tree = self._parse(sql)
        tables = self._tables(tree)
        self._reject_averaged_averages(tree)
        self._reject_unknown_names(tree, tables)
        self._reject_arbitrary_rows(tree)
        rows, columns = self._run(tree.sql(dialect="duckdb"))
        if len(rows) != 1 or columns != 1:
            shape = f"{'more than one row' if len(rows) > 1 else f'{len(rows)} row(s)'} and {columns} column(s)"
            raise UnusableQueryError(f"The query must return one row and one column, but it returns {shape}.")
        raw = rows[0][0]
        if raw is None:
            raise UnusableQueryError("The query returns NULL: no row matches its filters. Check the names and dates.")
        raw = float(raw) if isinstance(raw, Decimal) else raw
        samples = {t.name for t in tables if t.sample}
        return Value(raw, bool(samples), self._margin(tree, samples) if samples and _is_number(raw) else 0.0)

    def _margin(self, tree: exp.Expression, samples: set[str]) -> float | None:
        """How far a sample may be from the truth: the spread of the same query over ten slices of the sample."""
        values = []
        for i in range(_SLICES):
            part = tree.copy()
            ctes = _cte_references(part)
            for node in [n for n in part.find_all(exp.Table) if n.name in samples and id(n) not in ctes]:
                rows = exp.select("*").from_(node.name).where(f"rowid % {_SLICES} = {i}")
                node.replace(
                    exp.Subquery(this=rows, alias=exp.TableAlias(this=exp.to_identifier(node.alias or node.name)))
                )
            try:
                rows, _ = self._run(part.sql(dialect="duckdb"))
            except UnusableQueryError:
                return None
            if len(rows) != 1 or rows[0][0] is None:
                return None
            values.append(float(rows[0][0]))
        return _STANDARD_ERRORS * stdev(values) / _SLICES**0.5

    def _parse(self, sql: str) -> exp.Expression:
        try:
            statements = sqlglot.parse(sql, read="duckdb")
        except sqlglot.errors.SqlglotError as error:
            raise UnusableQueryError(f"The SQL does not parse: {_plain(error)}") from error
        if len(statements) != 1 or not isinstance(statements[0], exp.Select | exp.SetOperation):
            raise UnusableQueryError("Exactly one SELECT is allowed.")
        tree = statements[0]
        if tree.find(exp.Placeholder, exp.Parameter):
            raise UnusableQueryError("The query has a parameter. Write the id of a hidden figure, such as F2, instead.")
        if any(node.is_string and "\\\\" in node.name for node in tree.find_all(exp.Literal)):
            raise UnusableQueryError(
                "A backslash in a DuckDB string stands for itself. Write it once: '\\[', not '\\\\['."
            )
        for node in tree.find_all(exp.Func):
            if (node.name if isinstance(node, exp.Anonymous) else node.sql_name()).lower() in _FORBIDDEN_FUNCTIONS:
                raise UnusableQueryError("Functions that read files or the environment are not allowed.")
        return tree

    def _tables(self, tree: exp.Expression) -> list[Any]:
        real = []
        ctes = _cte_references(tree)
        for node in tree.find_all(exp.Table):
            if id(node) in ctes:
                continue
            table = None if node.db or node.catalog else self.catalog.table(node.name)
            if table is None:
                known = ", ".join(t.name for t in self.catalog.tables)
                raise UnusableQueryError(f"There is no table {node.sql()}. The tables are {known}.")
            real.append(table)
        if not real or not tree.find(exp.Column, exp.Count):
            raise UnusableQueryError("The query does not read any data; it must compute the value from the tables.")
        return real

    def _reject_averaged_averages(self, tree: exp.Expression) -> None:
        for aggregate in tree.find_all(*_AVERAGES):
            for column in aggregate.find_all(exp.Column):
                if column.name.lower() in self.catalog.pre_averaged:
                    raise UnusableQueryError(
                        f"{column.name} is already an average, so it cannot be averaged again. "
                        "Follow its description to combine rows."
                    )

    def _reject_unknown_names(self, tree: exp.Expression, tables: list[Table]) -> None:
        def values(column: exp.Expression) -> set[str]:
            columns = (self.names.get(table.name, {}).get(column.name.lower(), set()) for table in tables)
            return set().union(*columns)

        for node in tree.find_all(exp.EQ, exp.In):
            sides = [node.this, *node.expressions, node.args.get("expression")]
            known = next((values(s) for s in sides if isinstance(s, exp.Column)), None)
            for side in sides:
                if known and isinstance(side, exp.Literal) and side.is_string and side.name not in known:
                    closest = "; ".join(_closest(side.name, known))
                    raise UnusableQueryError(f"The data has no {side.name!r}. The closest names are: {closest}.")
        for node in tree.find_all(exp.Like, exp.ILike):
            column, pattern = node.this, node.expression
            lowered = isinstance(column, exp.Lower)
            column = column.this if lowered else column
            if not isinstance(column, exp.Column) or not isinstance(pattern, exp.Literal):
                continue
            known = values(column)
            written = {v.lower() for v in known} if lowered else known
            if (
                not known
                or node.args.get("negate")
                or node.find_ancestor(exp.Not, exp.Or)
                or _any_like(pattern.name, written, node)
            ):
                continue
            closest = "; ".join(_closest(pattern.name.strip("%"), known))
            raise UnusableQueryError(f"No name in the data is like {pattern.name!r}. The closest are: {closest}.")

    def _reject_arbitrary_rows(self, tree: exp.Expression) -> None:
        """LIMIT without ORDER BY keeps any row, so two runs of the same query could disagree."""
        for node in tree.find_all(exp.Select):
            if not node.args.get("limit") or node.args.get("order"):
                continue
            whole = node.copy()
            whole.set("limit", None)
            try:
                rows, _ = self._run(f"select distinct * from ({whole.sql(dialect='duckdb')})")
            except UnusableQueryError:
                continue
            if len(rows) > 1:
                raise UnusableQueryError(
                    "LIMIT without ORDER BY picks one of several different rows. Filter to the one you mean."
                )

    def _run(self, sql: str) -> tuple[list[tuple], int]:
        timer = threading.Timer(self.timeout_s, self.con.interrupt)
        timer.start()
        try:
            cursor = self.con.execute(sql)
            return cursor.fetchmany(2), len(cursor.description or [])
        except duckdb.InterruptException as error:
            raise UnusableQueryError(f"The query took longer than {self.timeout_s:g} seconds.") from error
        except duckdb.Error as error:
            raise UnusableQueryError(f"The query failed: {error}") from error
        finally:
            timer.cancel()


def _any_like(pattern: str, values: set[str], node: exp.Expression) -> bool:
    regex = "".join({"%": ".*", "_": "."}.get(c, re.escape(c)) for c in pattern)
    flags = re.DOTALL | (re.IGNORECASE if isinstance(node, exp.ILike) else 0)
    return any(re.fullmatch(regex, value, flags) for value in values)


def _closest(name: str, values: set[str], count: int = 8) -> list[str]:
    words = _words(name)

    def score(value: str) -> float:
        shared = len(words & _words(value)) / max(len(words), 1)
        return shared + SequenceMatcher(None, name.lower(), value.lower()).ratio()

    return sorted(values, key=lambda v: (-score(v), v))[:count]


def _words(name: str) -> set[str]:
    return set(re.findall(r"\d+|\w{3,}", name.lower()))


def _is_number(raw: Any) -> bool:
    return isinstance(raw, int | float) and not isinstance(raw, bool)


def _plain(error: Exception) -> str:
    return re.sub(r"\x1b\[\d*m", "", str(error))


def _cte_references(tree: exp.Expression) -> set[int]:
    try:
        references = {
            id(node)
            for scope in traverse_scope(tree)
            for node, source in scope.selected_sources.values()
            if isinstance(node, exp.Table) and isinstance(source, Scope)
        }
    except sqlglot.errors.SqlglotError as error:
        raise UnusableQueryError(f"The table names do not resolve: {_plain(error)}") from error
    # In a recursive CTE's first arm DuckDB reads the real table of that name; sqlglot reports the CTE.
    for cte in tree.find_all(exp.CTE):
        if isinstance(cte.this, exp.SetOperation):
            references -= {id(t) for t in cte.this.left.find_all(exp.Table) if t.name == cte.alias}
    return references
