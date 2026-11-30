# Plan: Step 1 — Database Setup (Spendly)

## Context

Spendly (`expense-tracker/`) is a teaching project: a Flask expense tracker built step by step. This spec (`.claude/specs/01-database-setup.md`) calls for replacing the comment-only stub `database/db.py` with a working SQLite data layer — the foundation for all later steps (auth, profile, expenses). No new routes; placeholder routes in `app.py` stay untouched.

Decisions confirmed with the user:
- DB file: `spendly.db` in `expense-tracker/` (already covered by `*.db` in `.gitignore`)
- Include a pytest suite (`tests/test_db.py`) — pytest is already in requirements.txt
- `get_db()` returns a plain fresh `sqlite3.Connection` per call (no flask.g caching)

## Files to change

1. **`expense-tracker/database/db.py`** — full implementation (currently a 5-line comment stub)
2. **`expense-tracker/app.py`** — add imports + startup init/seed calls
3. **`expense-tracker/tests/test_db.py`** — new test file
4. **`expense-tracker/conftest.py`** — new file: puts `expense-tracker/` on `sys.path` and provides a fresh-DB fixture

## 1. `database/db.py`

```python
import sqlite3
from werkzeug.security import generate_password_hash

DB_NAME = "spendly.db"   # resolved relative to expense-tracker/ project root

def get_db():
    """Fresh SQLite connection: Row rows, foreign keys ON. Caller closes it."""
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db():
    conn = get_db()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            created_at TEXT DEFAULT (datetime('now'))
        );
        CREATE TABLE IF NOT EXISTS expenses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id),
            amount REAL NOT NULL,
            category TEXT NOT NULL,
            date TEXT NOT NULL,          -- YYYY-MM-DD
            description TEXT,
            created_at TEXT DEFAULT (datetime('now'))
        );
    """)
    conn.commit()
    conn.close()

def seed_db():
    conn = get_db()
    if conn.execute("SELECT 1 FROM users LIMIT 1").fetchone():
        conn.close()
        return                      # already seeded — never duplicate
    cursor = conn.execute(
        "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
        ("Demo User", "demo@spendly.com",
         generate_password_hash("demo123")),
    )
    demo_id = cursor.lastrowid
    conn.executemany(
        "INSERT INTO expenses (user_id, amount, category, date, description) "
        "VALUES (?, ?, ?, ?, ?)",
        [(demo_id, amt, cat, date, desc), ...],   # 8 rows, see below
    )
    conn.commit()
    conn.close()
```

Seed expenses — exactly 8, all linked to the demo user, at least one per fixed category
(Food, Transport, Bills, Health, Entertainment, Shopping, Other = 7 categories → 8 rows),
dates spread across the current month in `YYYY-MM-DD`:

| amount | category | date | description |
|---|---|---|---|
| 24.50 | Food | current month, day 2 | Lunch at a café |
| 45.00 | Transport | day 4 | Metro card top-up |
| 120.00 | Bills | day 6 | Internet bill |
| 30.00 | Health | day 8 | Pharmacy |
| 18.00 | Entertainment | day 10 | Cinema ticket |
| 65.75 | Shopping | day 12 | Household supplies |
| 12.99 | Food | day 15 | Coffee beans |
| 40.00 | Other | day 18 | Gift for a friend |

Dates computed as `f"{today.year:04d}-{today.month:02d}-{day:02d}"` via `datetime.date.today()`
so they always land in the current month. To avoid seeding future dates when the month is young,
clamp each day to `min(day, today.day)`.

Rules honored: parameterized queries only; no ORM; `PRAGMA foreign_keys = ON` on every
connection (inside `get_db()` so all callers get it); `amount` stored as REAL; password hashed
with `werkzeug.security.generate_password_hash`.

## 2. `app.py` (minimal touch)

Add to the import block and after `app = Flask(__name__)`, before the routes section:

```python
from database.db import get_db, init_db, seed_db

with app.app_context():
    init_db()
    seed_db()
```

`get_db` is imported now so later steps can use it (spec §6). No route changes.

## 3. `conftest.py` + `tests/test_db.py`

pytest's default (prepend) import mode puts `tests/` — not `expense-tracker/` — on `sys.path`,
so `import database.db` would fail. A `conftest.py` at `expense-tracker/` fixes that and holds a
shared fixture that points `db.DB_NAME` at a fresh tmp file per test:

```python
# expense-tracker/conftest.py
import pytest
from database import db

@pytest.fixture
def fresh_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_NAME", str(tmp_path / "test.db"))
    db.init_db()
    return db
```

Tests in `tests/test_db.py`, each using `fresh_db`:
1. `init_db` creates both tables; calling it twice does not fail (idempotent)
2. `get_db` rows support dict-like access (`row["email"]`) and `PRAGMA foreign_keys` reads 1
3. `seed_db` inserts 1 demo user whose `check_password_hash(..., "demo123")` is true, and exactly 8 expenses covering all 7 categories with `YYYY-MM-DD` dates
4. `seed_db` twice → still 1 user and 8 expenses (no duplicates)
5. Duplicate email insert raises `sqlite3.IntegrityError`
6. Expense with nonexistent `user_id` raises `sqlite3.IntegrityError` (proves FK enforcement)

Plus one smoke test: the Flask app imports cleanly and `app.test_client().get("/")` returns 200.

## Verification

```bash
cd expense-tracker
.venv/bin/python -m pytest -v                 # all tests pass
.venv/bin/python -c "import app"              # creates spendly.db and seeds it
.venv/bin/python - <<'PY'                     # inspect seeded data
import sqlite3
c = sqlite3.connect("spendly.db")
print(c.execute("SELECT email FROM users").fetchall())
print(c.execute("SELECT category, COUNT(*) FROM expenses GROUP BY category").fetchall())
PY
rm spendly.db                                 # clean up after inspection
.venv/bin/python app.py                       # dev server starts, pages render
```

Then commit on `feature/database-setup` and push.
