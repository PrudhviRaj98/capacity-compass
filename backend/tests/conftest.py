"""Test fixtures.

The API tests run against a database built from the real extracts rather than
a synthetic fixture. The read model is the product, so testing a hand-made
stand-in would mostly prove that the stand-in was well made.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_ROOT.parent

# Both the app and the ETL are importable from the repository root.
for path in (str(REPO_ROOT), str(BACKEND_ROOT)):
    if path not in sys.path:
        sys.path.insert(0, path)


@pytest.fixture(scope="session")
def database(tmp_path_factory) -> Path:
    """Build the read model once for the whole session.

    Reuses an existing build when one is present, which keeps the common case
    fast; CI starts clean and builds it.
    """
    existing = BACKEND_ROOT / "capacity.db"
    if existing.exists():
        return existing

    from etl.build_db import main

    destination = tmp_path_factory.mktemp("read-model") / "capacity.db"
    assert main(["--output", str(destination)]) == 0
    return destination


@pytest.fixture(scope="session")
def client(database: Path) -> TestClient:
    from app.settings import get_settings

    get_settings.cache_clear()
    settings = get_settings()
    settings.database_path = database

    from app.main import app

    with TestClient(app) as test_client:
        yield test_client
