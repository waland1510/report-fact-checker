"""A data folder is a catalog.json and the files it names. Nothing outside the catalog can be queried."""

from __future__ import annotations

from pathlib import Path

import duckdb
from pydantic import BaseModel, Field


class Table(BaseModel):
    name: str = Field(pattern=r"^[a-z_][a-z0-9_]*$")
    file: str = Field(pattern=r"^[\w-]+\.(parquet|csv)$")
    description: str
    columns: dict[str, str]
    pre_averaged: list[str] = Field(default_factory=list)
    sample: bool = False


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

    def connect(self, folder: Path) -> duckdb.DuckDBPyConnection:
        con = duckdb.connect(":memory:")
        for table in self.tables:
            path = (folder / table.file).as_posix().replace("'", "''")
            con.execute(f"create table {table.name} as select * from '{path}'")
        con.execute("set enable_external_access = false")
        con.execute("set lock_configuration = true")
        return con

    def names_with_digits(self, con: duckdb.DuckDBPyConnection) -> frozenset[str]:
        names: set[str] = set()
        for table in self.tables:
            for column, kind in con.execute(
                "select column_name, data_type from information_schema.columns where table_name = ?", [table.name]
            ).fetchall():
                if kind == "VARCHAR":
                    query = f'select distinct "{column}" from {table.name} where regexp_matches("{column}", \'[0-9]\')'
                    names |= {row[0] for row in con.execute(query).fetchall()}
        return frozenset(n for n in names if any(c.isalpha() for c in n))

    def describe(self) -> str:
        lines: list[str] = []
        for table in self.tables:
            lines.append(f"table {table.name}: {table.description}")
            lines += [f"  {column}: {meaning}" for column, meaning in table.columns.items()]
        return "\n".join(lines)
