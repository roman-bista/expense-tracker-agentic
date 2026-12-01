"""Unit tests for the _profile_categories helper (Step 5)."""

import pytest

from database import db


@pytest.fixture
def app_module(fresh_db):
    import app as module
    fresh_db.seed_db()
    return module


def _demo_user_id(conn, email="demo@spendly.com"):
    return conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()["id"]


def test_demo_categories_ordered_with_known_extremes(app_module):
    conn = app_module.get_db()
    try:
        user_id = _demo_user_id(conn)
        categories = app_module._profile_categories(conn, user_id)
    finally:
        conn.close()

    assert len(categories) == 7
    amounts = [c["amount"] for c in categories]
    assert amounts == sorted(amounts, reverse=True)
    assert categories[0]["name"] == "Bills"
    assert categories[0]["amount"] == pytest.approx(120.00)
    assert categories[-1]["name"] == "Entertainment"
    assert categories[-1]["amount"] == pytest.approx(18.00)


def test_percentages_sum_to_about_one_hundred(app_module):
    conn = app_module.get_db()
    try:
        user_id = _demo_user_id(conn)
        categories = app_module._profile_categories(conn, user_id)
    finally:
        conn.close()

    total = sum(c["percent"] for c in categories)
    assert abs(total - 100.0) < 0.5


def test_percent_is_rounded_to_one_decimal(app_module):
    conn = app_module.get_db()
    try:
        user_id = _demo_user_id(conn)
        categories = app_module._profile_categories(conn, user_id)
    finally:
        conn.close()

    for cat in categories:
        assert isinstance(cat["percent"], float)
        assert cat["percent"] == round(cat["percent"], 1)
        assert set(cat) == {"name", "amount", "percent"}


def test_empty_account_returns_empty_list(app_module):
    conn = app_module.get_db()
    try:
        cursor = conn.execute(
            "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
            ("No Spend", "nospend@example.com", "x"),
        )
        conn.commit()
        user_id = cursor.lastrowid
        categories = app_module._profile_categories(conn, user_id)
    finally:
        conn.close()

    assert categories == []


def test_categories_are_isolated_per_user(app_module):
    conn = app_module.get_db()
    try:
        cursor = conn.execute(
            "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
            ("Other User", "other@example.com", "x"),
        )
        conn.commit()
        other_id = cursor.lastrowid
        conn.executemany(
            "INSERT INTO expenses (user_id, amount, category, date, description)"
            " VALUES (?, ?, ?, ?, ?)",
            [
                (other_id, 200.0, "Travel", "2026-01-05", "Flight"),
                (other_id, 50.0, "Travel", "2026-01-06", "Hotel"),
            ],
        )
        conn.commit()

        other_categories = app_module._profile_categories(conn, other_id)
        demo_categories = app_module._profile_categories(conn, _demo_user_id(conn))
    finally:
        conn.close()

    assert other_categories == [
        {"name": "Travel", "amount": pytest.approx(250.0), "percent": 100.0}
    ]
    assert all(c["name"] != "Travel" for c in demo_categories)
    assert len(demo_categories) == 7
