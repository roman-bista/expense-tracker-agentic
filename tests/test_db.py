"""Tests for the Step 1 data layer (database/db.py)."""

import re
import sqlite3
from datetime import date

import pytest
from werkzeug.security import check_password_hash


def _tables(conn):
    rows = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
    return {row["name"] for row in rows}


def _count(conn, table):
    return conn.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()["n"]


def test_init_db_creates_both_tables(fresh_db):
    conn = fresh_db.get_db()
    try:
        assert {"users", "expenses"} <= _tables(conn)
    finally:
        conn.close()


def test_init_db_is_idempotent(fresh_db):
    fresh_db.init_db()  # second call must not raise
    conn = fresh_db.get_db()
    try:
        assert {"users", "expenses"} <= _tables(conn)
    finally:
        conn.close()


def test_get_db_gives_row_access_and_enforces_foreign_keys(fresh_db):
    conn = fresh_db.get_db()
    try:
        row = conn.execute("SELECT 1 AS one").fetchone()
        assert row["one"] == 1
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    finally:
        conn.close()


def test_seed_db_inserts_demo_user_with_hashed_password(fresh_db):
    fresh_db.seed_db()
    conn = fresh_db.get_db()
    try:
        assert _count(conn, "users") == 1
        user = conn.execute("SELECT * FROM users").fetchone()
        assert user["name"] == "Demo User"
        assert user["email"] == "demo@spendly.com"
        assert user["password_hash"] != "demo123"
        assert check_password_hash(user["password_hash"], "demo123")
    finally:
        conn.close()


def test_seed_db_inserts_eight_expenses_across_all_categories(fresh_db):
    fresh_db.seed_db()
    conn = fresh_db.get_db()
    try:
        expenses = conn.execute("SELECT * FROM expenses").fetchall()
        assert len(expenses) == 8

        demo_id = conn.execute("SELECT id FROM users").fetchone()["id"]
        assert all(e["user_id"] == demo_id for e in expenses)

        assert {e["category"] for e in expenses} == set(fresh_db.CATEGORIES)
        assert all(isinstance(e["amount"], float) and e["amount"] > 0 for e in expenses)

        prefix = f"{date.today():%Y-%m}-"
        for expense in expenses:
            assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", expense["date"]), expense["date"]
            assert expense["date"].startswith(prefix), expense["date"]
    finally:
        conn.close()


def test_seed_db_does_not_duplicate_on_repeated_runs(fresh_db):
    fresh_db.seed_db()
    fresh_db.seed_db()
    fresh_db.seed_db()

    conn = fresh_db.get_db()
    try:
        assert _count(conn, "users") == 1
        assert _count(conn, "expenses") == 8
    finally:
        conn.close()


def test_duplicate_email_is_rejected(fresh_db):
    fresh_db.seed_db()
    conn = fresh_db.get_db()
    try:
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
                ("Someone Else", "demo@spendly.com", "x"),
            )
    finally:
        conn.close()


def test_expense_with_unknown_user_is_rejected(fresh_db):
    conn = fresh_db.get_db()
    try:
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO expenses (user_id, amount, category, date)"
                " VALUES (?, ?, ?, ?)",
                (999_999, 10.0, "Food", "2026-01-01"),
            )
    finally:
        conn.close()


def test_app_starts_and_serves_landing_page(fresh_db):
    import app as app_module  # imported here so DB_NAME is already patched

    response = app_module.app.test_client().get("/")
    assert response.status_code == 200
