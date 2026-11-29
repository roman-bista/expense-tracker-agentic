"""Shared pytest fixtures.

This file also puts the project root (``expense-tracker/``) on ``sys.path``,
which pytest's default import mode otherwise does not do.
"""

import pytest

from database import db


@pytest.fixture
def fresh_db(tmp_path, monkeypatch):
    """A freshly initialised database in a temporary file."""
    monkeypatch.setattr(db, "DB_NAME", str(tmp_path / "test.db"))
    db.init_db()
    return db
