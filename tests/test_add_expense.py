"""Tests for the Step 7 add-expense route (spec: .claude/specs/07-add-expense.md).

``app`` is imported inside the fixtures, never at module scope: ``app.py`` runs
``init_db()``/``seed_db()`` on import, so a top-level import would create a real
``spendly.db`` in the project root before ``fresh_db`` has pointed the data layer
at a temporary file.
"""

import pytest

DEMO_EMAIL = "demo@spendly.com"
DEMO_PASSWORD = "demo123"

AMOUNT_MESSAGE = "Please enter a valid amount."
CATEGORY_MESSAGE = "Please choose a valid category."
DATE_MESSAGE = "Please enter a valid date."
SUCCESS_MESSAGE = "Expense added."

VALID = {
    "amount": "19.99",
    "category": "Food",
    "date": "2026-11-20",
    "description": "Groceries",
}


# ------------------------------------------------------------------ #
# Fixtures and helpers                                                #
# ------------------------------------------------------------------ #

@pytest.fixture
def client(fresh_db):
    """A test client whose requests hit the temporary database."""
    import app as app_module  # imported here so DB_NAME is already patched

    fresh_db.seed_db()  # idempotent: guarantees the demo user exists
    app_module.app.config["TESTING"] = True
    return app_module.app.test_client()


def _login(client, email=DEMO_EMAIL, password=DEMO_PASSWORD):
    return client.post("/login", data={"email": email, "password": password})


def _body(response):
    return response.get_data(as_text=True)


def _post(client, **overrides):
    return client.post("/expenses/add", data={**VALID, **overrides})


def _session_user_id(client):
    with client.session_transaction() as sess:
        return sess.get("user_id")


def _expenses(fresh_db, user_id=None):
    conn = fresh_db.get_db()
    try:
        if user_id is None:
            return conn.execute(
                "SELECT * FROM expenses ORDER BY id"
            ).fetchall()
        return conn.execute(
            "SELECT * FROM expenses WHERE user_id = ? ORDER BY id", (user_id,)
        ).fetchall()
    finally:
        conn.close()


def _expense_count(fresh_db):
    conn = fresh_db.get_db()
    try:
        return conn.execute("SELECT COUNT(*) AS n FROM expenses").fetchone()["n"]
    finally:
        conn.close()


def _register(client, email="alice@example.com", name="Alice Smith"):
    return client.post(
        "/register",
        data={"name": name, "email": email, "password": "password123"},
    )


# ------------------------------------------------------------------ #
# Access control                                                      #
# ------------------------------------------------------------------ #

def test_get_add_expense_redirects_when_logged_out(client):
    response = client.get("/expenses/add")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")


def test_post_add_expense_redirects_when_logged_out(client, fresh_db):
    before = _expense_count(fresh_db)

    response = client.post("/expenses/add", data=VALID)

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")
    assert _expense_count(fresh_db) == before


# ------------------------------------------------------------------ #
# GET                                                                 #
# ------------------------------------------------------------------ #

def test_get_add_expense_returns_form(client):
    _login(client)

    response = client.get("/expenses/add")

    assert response.status_code == 200
    body = _body(response)
    assert 'name="amount"' in body
    assert 'name="category"' in body
    assert 'name="date"' in body
    assert 'name="description"' in body


def test_get_add_expense_lists_every_category(client):
    _login(client)

    body = _body(client.get("/expenses/add"))

    for category in (
        "Food", "Transport", "Bills", "Health",
        "Entertainment", "Shopping", "Other",
    ):
        assert f">{category}<" in body


# ------------------------------------------------------------------ #
# Successful insert                                                   #
# ------------------------------------------------------------------ #

def test_valid_post_redirects_to_profile(client, fresh_db):
    _login(client)

    response = _post(client)

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/profile")


def test_valid_post_shows_flash(client):
    _login(client)

    _post(client)

    body = _body(client.get("/profile"))
    assert SUCCESS_MESSAGE in body


def test_valid_post_inserts_row_for_session_user(client, fresh_db):
    _login(client)
    user_id = _session_user_id(client)

    _post(client)

    rows = _expenses(fresh_db, user_id)
    added = [row for row in rows if row["date"] == "2026-11-20"]
    assert len(added) == 1
    assert added[0]["amount"] == pytest.approx(19.99)
    assert added[0]["category"] == "Food"
    assert added[0]["description"] == "Groceries"


def test_profile_totals_update_after_insert(client):
    _login(client)
    _post(client)

    body = _body(client.get("/profile"))

    assert "$376.23" in body  # 356.24 seeded + 19.99
    assert ">9<" in body      # 8 seeded + 1 new transaction


def test_empty_description_stored_as_null(client, fresh_db):
    _login(client)

    _post(client, description="")

    conn = fresh_db.get_db()
    try:
        row = conn.execute(
            "SELECT description FROM expenses WHERE date = ?", ("2026-11-20",)
        ).fetchone()
    finally:
        conn.close()
    assert row["description"] is None


# ------------------------------------------------------------------ #
# Validation errors                                                   #
# ------------------------------------------------------------------ #

@pytest.mark.parametrize("amount", ["", "0", "-5", "abc"])
def test_invalid_amount_shows_error_and_inserts_nothing(client, fresh_db, amount):
    _login(client)
    before = _expense_count(fresh_db)

    response = _post(client, amount=amount)

    assert response.status_code == 400
    assert AMOUNT_MESSAGE in _body(response)
    assert _expense_count(fresh_db) == before


def test_forged_category_shows_error_and_inserts_nothing(client, fresh_db):
    _login(client)
    before = _expense_count(fresh_db)

    response = _post(client, category="Groceries")

    assert response.status_code == 400
    assert CATEGORY_MESSAGE in _body(response)
    assert _expense_count(fresh_db) == before


@pytest.mark.parametrize("date", ["", "not-a-date", "2026-13-45"])
def test_invalid_date_shows_error_and_inserts_nothing(client, fresh_db, date):
    _login(client)
    before = _expense_count(fresh_db)

    response = _post(client, date=date)

    assert response.status_code == 400
    assert DATE_MESSAGE in _body(response)
    assert _expense_count(fresh_db) == before


def test_error_rerenders_with_submitted_values(client):
    _login(client)

    body = _body(
        _post(client, amount="abc", category="Shopping", description="Kept note")
    )

    assert 'value="abc"' in body
    assert 'value="2026-11-20"' in body
    assert 'value="Kept note"' in body
    assert 'value="Shopping" selected' in body


# ------------------------------------------------------------------ #
# Per-user isolation                                                  #
# ------------------------------------------------------------------ #

def test_expense_is_scoped_to_signed_in_user(client, fresh_db):
    _register(client)  # registers and keeps us logged out
    client.get("/logout")
    _login(client, "alice@example.com", "password123")

    _post(client)

    alice_id = _session_user_id(client)
    alice_expenses = _expenses(fresh_db, alice_id)
    assert any(row["date"] == "2026-11-20" for row in alice_expenses)

    # The demo user's profile must not show Alice's expense.
    client.get("/logout")
    _login(client)
    body = _body(client.get("/profile"))
    assert "Groceries" not in body
