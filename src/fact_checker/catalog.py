"""A data folder is a catalog.json and the files it names. Nothing outside the catalog can be queried."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import duckdb
from pydantic import BaseModel, Field

Names = dict[str, dict[str, set[str]]]


class Table(BaseModel):
    name: str = Field(pattern=r"^[a-z_][a-z0-9_]*$")
    file: str = Field(pattern=r"^[\w-]+\.(parquet|csv)$")
    description: str
    columns: dict[str, str]
    pre_averaged: list[str] = Field(default_factory=list)
    sample: bool = False
    released: str | None = Field(default=None, pattern=r"^[a-z_][a-z0-9_]*$")


class Catalog(BaseModel):
    tables: list[Table]

    @classmethod
    def load(cls, folder: Path) -> Catalog:
        return cls.model_validate_json((folder / "catalog.json").read_text())

    def table(self, name: str) -> Table | None:
        return next((t for t in self.tables if t.name == name), None)

    @property
    def pre_averaged(self) -> set[str]:
        return {column for table in self.tables for column in table.pre_averaged}

    def connect(self, folder: Path, published: date | None = None) -> duckdb.DuckDBPyConnection:
        """The newest release of each table, or the one that was current on the day a report was published."""
        if published and not any(table.released for table in self.tables):
            raise ValueError("none of these tables keeps its past releases, so a publication date has no use")
        con = duckdb.connect(":memory:")
        for table in self.tables:
            path = (folder / table.file).as_posix().replace("'", "''")
            rows = f"select * from '{path}'"
            if table.released:
                until = f"where {table.released} <= date '{published}'" if published else ""
                (release,) = con.execute(f"select max({table.released}) from '{path}' {until}").fetchone()
                if release is None:
                    raise ValueError(f"{table.name} has no release from {published} or earlier")
                rows = f"select * exclude ({table.released}) from '{path}' where {table.released} = date '{release}'"
            con.execute(f"create table {table.name} as {rows}")
        con.execute("set enable_external_access = false")
        con.execute("set lock_configuration = true")
        return con

    def names(self, con: duckdb.DuckDBPyConnection) -> Names:
        """Every value of every text column, by table and column."""
        names: Names = {}
        for table in self.tables:
            for column, kind in con.execute(
                "select column_name, data_type from information_schema.columns where table_name = ?", [table.name]
            ).fetchall():
                if kind == "VARCHAR":
                    values = con.execute(f'select distinct "{column}" from {table.name}').fetchall()
                    names.setdefault(table.name, {})[column.lower()] = {
                        value for (value,) in values if value is not None
                    }
        return names

    def describe(self) -> str:
        lines: list[str] = []
        for table in self.tables:
            lines.append(f"table {table.name}: {table.description}")
            lines += [f"  {column}: {meaning}" for column, meaning in table.columns.items()]
        return "\n".join(lines)


def with_digits(names: Names) -> frozenset[str]:
    values = {value for table in names.values() for column in table.values() for value in column}
    return frozenset(v for v in values if any(c.isdigit() for c in v) and any(c.isalpha() for c in v))
