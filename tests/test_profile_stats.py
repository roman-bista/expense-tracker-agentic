"""Tests for ``_profile_stats`` (Step 5 profile summary tiles)."""

import pytest

DEMO_EMAIL = "demo@spendly.com"

EXPECTED_LABELS = ["Total spent", "Transactions", "Top category"]
EM_DASH = "—"


@pytest.fixture
def app_module(fresh_db):
    import app as module

    fresh_db.seed_db()
    return module


def _stats(app_module, user_id):
    conn = app_module.get_db()
    try:
        return app_module._profile_stats(conn, user_id)
    finally:
        conn.close()


def _user_id(conn, email):
    row = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
    assert row is not None
    return row["id"]


def _create_user(conn, email):
    cursor = conn.execute(
        "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
        ("Test User", email, "x"),
    )
    conn.commit()
    return cursor.lastrowid


def _add_expense(conn, user_id, amount, category, date="2026-11-01"):
    conn.execute(
        "INSERT INTO expenses (user_id, amount, category, date) VALUES (?, ?, ?, ?)",
        (user_id, amount, category, date),
    )
    conn.commit()


def test_demo_user_stats(app_module):
    conn = app_module.get_db()
    try:
        user_id = _user_id(conn, DEMO_EMAIL)
    finally:
        conn.close()

    tiles = _stats(app_module, user_id)

    assert [tile["label"] for tile in tiles] == EXPECTED_LABELS
    assert [tile["value"] for tile in tiles] == ["$356.24", "8", "Bills"]
    for tile in tiles:
        assert set(tile) == {"label", "value"}


def test_empty_account_stats(app_module):
    conn = app_module.get_db()
    try:
        user_id = _create_user(conn, "empty@example.com")
    finally:
        conn.close()

    tiles = _stats(app_module, user_id)

    assert [tile["label"] for tile in tiles] == EXPECTED_LABELS
    assert [tile["value"] for tile in tiles] == ["$0.00", "0", EM_DASH]


def test_top_category_uses_spend_not_frequency(app_module):
    conn = app_module.get_db()
    try:
        user_id = _create_user(conn, "frequency@example.com")
        _add_expense(conn, user_id, 5.00, "Food")
        _add_expense(conn, user_id, 5.00, "Food")
        _add_expense(conn, user_id, 40.00, "Bills")
    finally:
        conn.close()

    tiles = _stats(app_module, user_id)

    by_label = {tile["label"]: tile["value"] for tile in tiles}
    assert by_label["Top category"] == "Bills"
    assert by_label["Total spent"] == "$50.00"
    assert by_label["Transactions"] == "3"


def test_stats_ignore_other_users(app_module):
    conn = app_module.get_db()
    try:
        mine = _create_user(conn, "mine@example.com")
        _add_expense(conn, mine, 10.00, "Food")

        other = _create_user(conn, "other@example.com")
        _add_expense(conn, other, 500.00, "Bills")
        _add_expense(conn, other, 300.00, "Bills")
    finally:
        conn.close()

    tiles = _stats(app_module, mine)

    assert [tile["value"] for tile in tiles] == ["$10.00", "1", "Food"]


def test_stats_isolated_between_two_custom_users(app_module):
    conn = app_module.get_db()
    try:
        first = _create_user(conn, "first@example.com")
        _add_expense(conn, first, 20.00, "Transport")

        second = _create_user(conn, "second@example.com")
        _add_expense(conn, second, 7.50, "Shopping")
    finally:
        conn.close()

    first_stats = _stats(app_module, first)
    second_stats = _stats(app_module, second)

    assert [tile["value"] for tile in first_stats] == ["$20.00", "1", "Transport"]
    assert [tile["value"] for tile in second_stats] == ["$7.50", "1", "Shopping"]
