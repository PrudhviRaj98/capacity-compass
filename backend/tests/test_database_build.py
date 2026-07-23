"""Publication guarantees for the generated SQLite read model."""

from __future__ import annotations

import sqlite3

import pandas as pd
import pytest

from etl.build_db import write_database


def test_write_database_publishes_a_complete_database(tmp_path):
    destination = tmp_path / "capacity.db"

    write_database(
        {"meta": pd.DataFrame([{"key": "snapshot", "value": "complete"}])},
        destination,
    )

    connection = sqlite3.connect(destination)
    try:
        assert connection.execute(
            "SELECT value FROM meta WHERE key = 'snapshot'"
        ).fetchone() == ("complete",)
        assert connection.execute("PRAGMA integrity_check").fetchone() == ("ok",)
    finally:
        connection.close()
    assert list(tmp_path.glob(".capacity.db.*.tmp")) == []


def test_failed_build_preserves_the_previous_database(tmp_path):
    destination = tmp_path / "capacity.db"
    original = b"last known good read model"
    destination.write_bytes(original)

    with pytest.raises(sqlite3.OperationalError):
        write_database(
            {"meta": pd.DataFrame([{"unexpected_column": "invalid"}])},
            destination,
        )

    assert destination.read_bytes() == original
    assert list(tmp_path.glob(".capacity.db.*.tmp")) == []
