"""Builds data/cpi and data/population from Statistics Canada's full-table CSV downloads.

Usage: python scripts/build_statcan.py FOLDER, where FOLDER holds the unzipped 18100004.csv, 17100009.csv,
17100040.csv, 17100121.csv and 17100059.csv from https://www150.statcan.gc.ca/n1/tbl/csv/<table>-eng.zip
"""

from __future__ import annotations

import sys
from pathlib import Path

import duckdb

DATA = Path(__file__).resolve().parents[1] / "data"
CITIES = "GEO not like '%,%'"


def main(folder: Path) -> None:
    def build(table: str, target: str, select: str) -> None:
        source = next(folder.rglob(f"{table}.csv")).as_posix()
        out = (DATA / target).as_posix()
        duckdb.sql(
            f"copy (select {select.format(source=f"read_csv('{source}', all_varchar = true)")} order by all) "
            f"to '{out}' (format parquet, compression zstd)"
        )
        print(target, duckdb.sql(f"select count(*) from '{out}'").fetchone()[0])

    build(
        "18100004",
        "cpi/cpi.parquet",
        "cast(REF_DATE || '-01' as date) as month, GEO as geography, \"Products and product groups\" as product, "
        "cast(VALUE as double) as index_value from {source} "
        f"where VALUE is not null and {CITIES} and REF_DATE between '2019-01' and '2025-12'",
    )
    build(
        "17100009",
        "population/population.parquet",
        "cast(REF_DATE as date) as day, GEO as geography, cast(VALUE as bigint) as people from {source} "
        "where VALUE is not null",
    )
    for table, target, column in (
        ("17100040", "international_migration", "Components of population growth"),
        ("17100059", "vital_events", "Estimates"),
    ):
        build(
            table,
            f"population/{target}.parquet",
            f"cast(REF_DATE || '-01' as date) as quarter_start, GEO as geography, \"{column}\" as component, "
            "cast(VALUE as bigint) as people from {source} where VALUE is not null",
        )
    build(
        "17100121",
        "population/non_permanent_residents.parquet",
        'cast(REF_DATE as date) as day, GEO as geography, "Non-permanent resident types" as type, '
        "cast(VALUE as bigint) as people from {source} where VALUE is not null",
    )


if __name__ == "__main__":
    main(Path(sys.argv[1]))
