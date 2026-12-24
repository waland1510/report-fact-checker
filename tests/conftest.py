from pathlib import Path

import pytest

from fact_checker.catalog import Catalog

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def data():
    return ROOT / "data" / "bixi"


@pytest.fixture(scope="session")
def catalog(data):
    return Catalog.load(data)


@pytest.fixture(scope="session")
def con(catalog, data):
    return catalog.connect(data)
