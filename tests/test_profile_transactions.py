"""Tests for the Step 5 transaction history helpers (_profile_transactions).

These call the helpers directly with a connection — the /profile route is
not exercised here because the sibling Step 5 helpers may still be stubs.
"""

import pytest

DEMO_EMAIL = "demo@spendly.com"

@pytest.fixture
def app_module(fresh_db):
    import app as module
    fresh_db.seed_db()
    return module

def _demo_user_id(conn):
    return conn.execute(
        "SELECT id FROM users WHERE email = ?", (DEMO_EMAIL,)
    ).fetchone()["id"]

def _add_user(conn, email):
    cursor = conn.execute(
        "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
        ("Other User", email, "x"),
    )
    conn.commit()
    return cursor.lastrowid

def _add_expense(conn, user_id, date, amount=10.0, category="Food",
                 description="desc"):
    cursor = conn.execute(
        "INSERT INTO expenses (user_id, amount, category, date, description)"
        " VALUES (?, ?, ?, ?, ?)",
        (user_id, amount, category, date, description),
    )
    conn.commit()
    return cursor.lastrowid

# ------------------------------------------------------------------ #
# Demo data: order and shape                                          #
# ------------------------------------------------------------------ #

def test_demo_user_gets_newest_first_rows(app_module):
    """The 8 seeded expenses come back newest first, already formatted."""
    conn = app_module.get_db()
    try:
        rows = app_module._profile_transactions(conn, _demo_user_id(conn))
    finally:
        conn.close()

    assert len(rows) == 8
    dates = [row["date"] for row in rows]
    assert dates == sorted(dates, reverse=True)
    assert set(dates) == {"Dec 1, 2026"}  # seeding clamps to today
    first = rows[0]
    assert first["description"] == "Coffee beans"
    assert first["category"] == "Food"
    assert first["amount"] == 12.99

# ------------------------------------------------------------------ #
# Limit                                                               #
# ------------------------------------------------------------------ #

def test_only_the_ten_most_recent_are_returned(app_module):
    conn = app_module.get_db()
    try:
        user_id = _demo_user_id(conn)
        # 12 rows, dates 2026-01-01 .. 2026-01-12: the two oldest (Jan 1-2)
        # must fall outside the cap.
        for day in range(1, 13):
            _add_expense(conn, user_id, f"2026-01-{day:02d}",
                         description=f"tx {day}")
        rows = app_module._profile_transactions(conn, user_id)
    finally:
        conn.close()

    assert len(rows) == 10
    assert rows[0]["date"] == "Jan 12, 2026"
    assert rows[-1]["date"] == "Jan 3, 2026"
    descriptions = {row["description"] for row in rows}
    assert "tx 1" not in descriptions
    assert "tx 2" not in descriptions

# ------------------------------------------------------------------ #
# Empty account and cross-user isolation                              #
# ------------------------------------------------------------------ #

def test_user_with_no_expenses_gets_an_empty_list(app_module):
    conn = app_module.get_db()
    try:
        user_id = _add_user(conn, "empty@example.com")
        assert app_module._profile_transactions(conn, user_id) == []
    finally:
        conn.close()

def test_other_users_rows_never_leak_in(app_module):
    conn = app_module.get_db()
    try:
        user_id = _add_user(conn, "isolated@example.com")
        other_id = _add_user(conn, "other@example.com")
        _add_expense(conn, other_id, "2026-06-01", amount=999.0,
                     description="not mine")
        rows = app_module._profile_transactions(conn, user_id)
    finally:
        conn.close()

    assert rows == []

# ------------------------------------------------------------------ #
# Description NULL handling                                           #
# ------------------------------------------------------------------ #

def test_null_description_becomes_empty_string(app_module):
    conn = app_module.get_db()
    try:
        user_id = _add_user(conn, "nulldesc@example.com")
        _add_expense(conn, user_id, "2026-03-10", description=None)
        rows = app_module._profile_transactions(conn, user_id)
    finally:
        conn.close()

    assert len(rows) == 1
    assert rows[0]["description"] == ""

# ------------------------------------------------------------------ #
# Date formatting                                                     #
# ------------------------------------------------------------------ #

@pytest.mark.parametrize("value, expected", [
    ("2026-11-18", "Nov 18, 2026"),
    ("2026-01-05", "Jan 5, 2026"),
])
def test_format_tx_date(value, expected):
    import app
    assert app._format_tx_date(value) == expected

@pytest.mark.parametrize("value", [None, "", "not-a-date", "18/11/2026"])
def test_format_tx_date_passes_bad_values_through(value):
    import app
    assert app._format_tx_date(value) == value
