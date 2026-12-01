"""Tests for the Step 7 add-expense route (spec: .claude/specs/07-add-expense.md).

``app`` is imported inside the fixtures, never at module scope: ``app.py`` runs
``init_db()``/``seed_db()`` on import, so a top-level import would create a real
``spendly.db`` in the project root before ``fresh_db`` has pointed the data layer
at a temporary file.
"""

import sqlite3

import pytest

from database.db import CATEGORIES

SUCCESS_MESSAGE = "Expense added."

DEMO_EMAIL = "demo@spendly.com"
DEMO_PASSWORD = "demo123"

VALID_LOGIN = {"email": DEMO_EMAIL, "password": DEMO_PASSWORD}

# The date submitted by an <input type="date"> and stored verbatim.
VALID_DATE = "2026-05-14"

VALID = {
    "amount": "24.50",
    "category": "Food",
    "date": VALID_DATE,
    "description": "Lunch",
}

# Categories the spec's example claims are forged / not in the fixed list.
FORGED_CATEGORY = "Drugs"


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


def _login(client):
    client.post("/login", data=VALID_LOGIN)


def _login_fresh_user(client, email="fresh@example.com"):
    """Register and sign in a user with no seeded expenses."""
    _register(client, "Fresh User", email)
    client.post("/login", data={"email": email, "password": "password123"})


def _post_expense(client, **overrides):
    return client.post("/expenses/add", data={**VALID, **overrides})


def _body(response):
    return response.get_data(as_text=True)


def _expenses(fresh_db):
    """Every row currently in expenses, newest id first."""
    conn = fresh_db.get_db()
    try:
        return conn.execute(
            "SELECT * FROM expenses ORDER BY id DESC"
        ).fetchall()
    finally:
        conn.close()


def _expense_count(fresh_db):
    return len(_expenses(fresh_db))


def _demo_user_id(fresh_db):
    conn = fresh_db.get_db()
    try:
        return conn.execute(
            "SELECT id FROM users WHERE email = ?", (DEMO_EMAIL,)
        ).fetchone()["id"]
    finally:
        conn.close()


def _register(client, name, email):
    client.post(
        "/register",
        data={"name": name, "email": email, "password": "password123"},
    )


# ------------------------------------------------------------------ #
# Access control                                                      #
# ------------------------------------------------------------------ #

def test_logged_out_get_redirects_to_login(client):
    response = client.get("/expenses/add")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")


def test_logged_out_post_redirects_to_login_and_inserts_nothing(client, fresh_db):
    before = _expense_count(fresh_db)

    response = _post_expense(client)

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")
    assert _expense_count(fresh_db) == before


# ------------------------------------------------------------------ #
# GET — the form                                                      #
# ------------------------------------------------------------------ #

def test_get_add_expense_renders_form_for_logged_in_user(client):
    _login(client)

    response = client.get("/expenses/add")

    assert response.status_code == 200
    body = _body(response)
    for field in ("amount", "category", "date", "description"):
        assert f'name="{field}"' in body


def test_get_add_expense_form_posts_to_itself(client):
    _login(client)

    body = _body(client.get("/expenses/add"))

    assert 'action="/expenses/add"' in body
    assert 'method="post"' in body.lower()


def test_get_add_expense_offers_every_category_from_categories(client):
    _login(client)

    body = _body(client.get("/expenses/add"))

    assert len(CATEGORIES) == 7  # the spec pins the list at 7 entries
    for category in CATEGORIES:
        assert f">{category}</option>" in body


def test_get_add_expense_submit_button_label(client):
    _login(client)

    body = _body(client.get("/expenses/add"))

    assert "Add expense" in body


def test_get_add_expense_amount_input_accepts_decimals(client):
    _login(client)

    body = _body(client.get("/expenses/add"))

    assert 'type="number"' in body
    assert 'step="0.01"' in body


def test_get_add_expense_description_is_optional(client):
    _login(client)

    body = _body(client.get("/expenses/add"))

    # The description input's tag must not carry the required attribute.
    tag = body.split('name="description"', 1)[1].split(">", 1)[0]
    assert "required" not in tag


# ------------------------------------------------------------------ #
# Success path                                                        #
# ------------------------------------------------------------------ #

def test_valid_expense_redirects_to_profile(client):
    _login(client)

    response = _post_expense(client)

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/profile")


def test_valid_expense_shows_confirmation_flash_on_profile(client):
    _login(client)

    response = client.post("/expenses/add", data=VALID, follow_redirects=True)

    assert response.status_code == 200
    assert SUCCESS_MESSAGE in _body(response)


def test_valid_expense_is_stored_with_submitted_values(client, fresh_db):
    _login(client)
    user_id = _demo_user_id(fresh_db)

    _post_expense(client)

    row = _expenses(fresh_db)[0]
    assert row["user_id"] == user_id
    assert row["amount"] == 24.50
    assert row["category"] == "Food"
    assert row["date"] == VALID_DATE
    assert row["description"] == "Lunch"


def test_amount_with_one_decimal_is_stored_as_real(client, fresh_db):
    _login(client)

    _post_expense(client, amount="12.5")

    assert _expenses(fresh_db)[0]["amount"] == 12.5


def test_description_whitespace_is_stripped(client, fresh_db):
    _login(client)

    _post_expense(client, description="  padded text  ")

    assert _expenses(fresh_db)[0]["description"] == "padded text"


def test_date_is_stored_exactly_as_submitted(client, fresh_db):
    _login(client)

    _post_expense(client, date="2025-01-31")

    assert _expenses(fresh_db)[0]["date"] == "2025-01-31"


def test_new_expense_appears_on_profile(client):
    _login_fresh_user(client)

    client.post("/expenses/add", data=VALID, follow_redirects=True)

    body = _body(client.get("/profile"))
    assert "Lunch" in body
    assert "May 14, 2026" in body
    assert "$24.50" in body


def test_new_expense_is_counted_in_profile_stats(client, fresh_db):
    _login_fresh_user(client)

    client.post("/expenses/add", data=VALID, follow_redirects=True)

    body = _body(client.get("/profile"))
    # "Total spent" is exactly the new amount and "Transactions" is 1.
    assert "$24.50" in body
    assert '<span class="profile-stat-value">1</span>' in body


def test_new_expense_category_appears_in_breakdown_with_right_percent(client):
    _login_fresh_user(client)

    client.post("/expenses/add", data=VALID, follow_redirects=True)

    body = _body(client.get("/profile"))
    # The sole expense is 100% of the breakdown, as a progress bar value.
    assert 'value="100.0" max="100"' in body
    assert "$24.50" in body


def test_breakdown_percent_reflects_the_new_expense(client):
    """A new Food expense shifts Food's share of the category breakdown."""
    _login_fresh_user(client)
    client.post(
        "/expenses/add",
        data={"amount": "30.00", "category": "Food", "date": VALID_DATE, "description": ""},
    )
    client.post(
        "/expenses/add",
        data={"amount": "10.00", "category": "Bills", "date": VALID_DATE, "description": ""},
    )

    body = _body(client.get("/profile"))
    # Food 30 of 40 total is 75%; Bills 10 is 25%.
    assert 'aria-label="Food: 75.0% of spending"' in body
    assert 'aria-label="Bills: 25.0% of spending"' in body


def test_success_flash_is_shown_once(client):
    _login(client)

    response = client.post("/expenses/add", data=VALID, follow_redirects=True)
    assert SUCCESS_MESSAGE in _body(response)

    assert SUCCESS_MESSAGE not in _body(client.get("/profile"))


def test_query_values_are_never_interpolated_into_sql(client, fresh_db):
    """A quote-laden description must be stored verbatim, not break the SQL."""
    _login(client)

    response = _post_expense(
        client, description="O'Reiley'); DROP TABLE expenses;--"
    )

    assert response.status_code == 302
    row = _expenses(fresh_db)[0]
    assert row["description"] == "O'Reiley'); DROP TABLE expenses;--"
    # The expenses table survived the injection attempt.
    conn = fresh_db.get_db()
    try:
        conn.execute("SELECT 1 FROM expenses LIMIT 1").fetchone()
    finally:
        conn.close()


# ------------------------------------------------------------------ #
# Failure modes                                                       #
# ------------------------------------------------------------------ #

@pytest.mark.parametrize(
    "overrides",
    [
        {"amount": ""},
        {"amount": "abc"},
        {"amount": "0"},
        {"amount": "0.00"},
        {"amount": "-5"},
        {"amount": "-0.01"},
    ],
)
def test_invalid_amount_is_rejected_and_inserts_nothing(client, fresh_db, overrides):
    _login(client)
    before = _expense_count(fresh_db)

    response = _post_expense(client, **overrides)

    assert response.status_code == 400
    assert _expense_count(fresh_db) == before


def test_missing_amount_is_rejected(client, fresh_db):
    _login(client)
    before = _expense_count(fresh_db)

    response = client.post("/expenses/add", data={**VALID, "amount": ""})

    assert response.status_code == 400
    assert _expense_count(fresh_db) == before


@pytest.mark.parametrize(
    "forged",
    ["", FORGED_CATEGORY, "food", "FOOD", "Food; DROP TABLE expenses;--"],
)
def test_forged_category_is_rejected_and_inserts_nothing(client, fresh_db, forged):
    _login(client)
    before = _expense_count(fresh_db)

    response = _post_expense(client, category=forged)

    assert response.status_code == 400
    assert _expense_count(fresh_db) == before


def test_post_with_no_category_field_is_rejected(client, fresh_db):
    _login(client)
    before = _expense_count(fresh_db)

    response = client.post(
        "/expenses/add",
        data={k: v for k, v in VALID.items() if k != "category"},
    )

    assert response.status_code == 400
    assert _expense_count(fresh_db) == before


@pytest.mark.parametrize(
    "bad_date",
    ["", "2026-13-45", "not-a-date", "2026/05/14", "14-05-2026"],
)
def test_invalid_date_is_rejected_and_inserts_nothing(client, fresh_db, bad_date):
    _login(client)
    before = _expense_count(fresh_db)

    response = _post_expense(client, date=bad_date)

    assert response.status_code == 400
    assert _expense_count(fresh_db) == before


def test_future_date_is_not_blocked(client, fresh_db):
    """The spec says future dates are not rejected."""
    _login(client)

    response = _post_expense(client, date="2099-01-01")

    assert response.status_code == 302
    assert _expenses(fresh_db)[0]["date"] == "2099-01-01"


def test_error_message_is_shown_on_the_form_page(client):
    _login(client)

    response = _post_expense(client, amount="abc")

    assert response.status_code == 400
    body = _body(response)
    assert '<div class="auth-error">' in body
    # The error block carries human-readable text, not an empty div.
    error_block = body.split('<div class="auth-error">', 1)[1].split("</div>", 1)[0]
    assert error_block.strip()


# ------------------------------------------------------------------ #
# Value preservation on error                                         #
# ------------------------------------------------------------------ #

def test_amount_and_date_are_repopulated_after_error(client):
    _login(client)

    response = _post_expense(client, amount="abc")

    body = _body(response)
    assert f'value="{VALID_DATE}"' in body
    assert f'value="{VALID["description"]}"' in body


def test_selected_category_is_preserved_after_error(client):
    _login(client)

    response = _post_expense(client, amount="abc", category="Bills")

    body = _body(response)
    # The Bills option is still the one marked selected.
    bills_option = body.split(">Bills</option>")[0].rsplit("<option", 1)[1]
    assert "selected" in bills_option


def test_description_is_repopulated_after_error(client):
    _login(client)

    response = _post_expense(client, amount="abc")

    assert f'value="Lunch"' in _body(response)


# ------------------------------------------------------------------ #
# Empty description                                                   #
# ------------------------------------------------------------------ #

def test_empty_description_is_stored_as_null(client, fresh_db):
    _login(client)

    response = _post_expense(client, description="")

    assert response.status_code == 302
    row = _expenses(fresh_db)[0]
    assert row["description"] is None


def test_whitespace_description_is_stored_as_null(client, fresh_db):
    _login(client)

    _post_expense(client, description="   ")

    assert _expenses(fresh_db)[0]["description"] is None


def test_missing_description_field_is_stored_as_null(client, fresh_db):
    _login(client)

    response = client.post(
        "/expenses/add",
        data={k: v for k, v in VALID.items() if k != "description"},
    )

    assert response.status_code == 302
    assert _expenses(fresh_db)[0]["description"] is None


def test_null_description_shows_empty_cell_on_profile(client):
    _login_fresh_user(client)

    client.post("/expenses/add", data={**VALID, "description": ""})

    body = _body(client.get("/profile"))
    # The row exists; the page must not render "None" as text.
    assert "$24.50" in body
    assert "None" not in body


# ------------------------------------------------------------------ #
# Per-user isolation                                                  #
# ------------------------------------------------------------------ #

def test_one_user_never_sees_another_users_expenses(client, fresh_db):
    _login(client)
    demo_id = _demo_user_id(fresh_db)

    # Demo adds an expense, then a second user registers and logs in.
    _post_expense(client, description="demo secret item")
    _register(client, "Bob", "bob@example.com")
    client.post("/login", data={"email": "bob@example.com", "password": "password123"})

    body = _body(client.get("/profile"))
    assert "demo secret item" not in body

    # Bob adds his own expense and sees it, still without seeing Demo's.
    client.post("/expenses/add", data={**VALID, "description": "bob secret item"})
    body = _body(client.get("/profile"))
    assert "bob secret item" in body
    assert "demo secret item" not in body

    # The DB keeps both rows under their own owners.
    rows = _expenses(fresh_db)
    owners = {(row["user_id"], row["description"]) for row in rows}
    assert (demo_id, "demo secret item") in owners


def test_new_expense_is_scoped_to_the_session_user(client, fresh_db):
    _login(client)

    _post_expense(client)

    assert _expenses(fresh_db)[0]["user_id"] == _demo_user_id(fresh_db)
