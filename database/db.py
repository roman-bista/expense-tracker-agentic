"""SQLite data layer for Spendly.

Step 1 of the project: everything the app persists (users, expenses) goes
through the three functions below.
"""

import sqlite3
from datetime import date

from werkzeug.security import generate_password_hash

# Database file, resolved against the working directory (the project root).
DB_NAME = "spendly.db"

# Fixed category list — keep in sync with the expense form in later steps.
CATEGORIES = (
    "Food",
    "Transport",
    "Bills",
    "Health",
    "Entertainment",
    "Shopping",
    "Other",
)

DEMO_NAME = "Demo User"
DEMO_EMAIL = "demo@spendly.com"
DEMO_PASSWORD = "demo123"


def get_db():
    """Return a SQLite connection with row_factory and foreign keys enabled.

    The caller owns the connection and is responsible for closing it.
    """
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """Create the tables if they do not exist yet.

    Safe to run on every startup — ``CREATE TABLE IF NOT EXISTS`` keeps this
    idempotent.
    """
    conn = get_db()
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                name          TEXT    NOT NULL,
                email         TEXT    UNIQUE NOT NULL,
                password_hash TEXT    NOT NULL,
                created_at    TEXT    DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS expenses (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id     INTEGER NOT NULL REFERENCES users(id),
                amount      REAL    NOT NULL,
                category    TEXT    NOT NULL,
                date        TEXT    NOT NULL,   -- YYYY-MM-DD
                description TEXT,
                created_at  TEXT    DEFAULT (datetime('now'))
            );
            """
        )
        conn.commit()
    finally:
        conn.close()


def _seed_expenses(today):
    """Eight development expenses, one per category (Food appears twice).

    Days are clamped to ``today.day`` so seeding never produces future dates.
    """
    rows = [
        (24.50, "Food", 2, "Lunch at a cafe"),
        (45.00, "Transport", 4, "Metro card top-up"),
        (120.00, "Bills", 6, "Internet bill"),
        (30.00, "Health", 8, "Pharmacy"),
        (18.00, "Entertainment", 10, "Cinema ticket"),
        (65.75, "Shopping", 12, "Household supplies"),
        (12.99, "Food", 15, "Coffee beans"),
        (40.00, "Other", 18, "Gift for a friend"),
    ]
    return [
        (amount, category, f"{today:%Y-%m}-{min(day, today.day):02d}", description)
        for amount, category, day, description in rows
    ]


def seed_db():
    """Insert demo data once. Repeated calls are a no-op."""
    conn = get_db()
    try:
        if conn.execute("SELECT 1 FROM users LIMIT 1").fetchone():
            return

        cursor = conn.execute(
            "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
            (DEMO_NAME, DEMO_EMAIL, generate_password_hash(DEMO_PASSWORD)),
        )
        user_id = cursor.lastrowid

        conn.executemany(
            "INSERT INTO expenses (user_id, amount, category, date, description)"
            " VALUES (?, ?, ?, ?, ?)",
            [(user_id, *row) for row in _seed_expenses(date.today())],
        )
        conn.commit()
    finally:
        conn.close()
