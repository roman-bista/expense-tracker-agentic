"""Tests for the Step 8 edit-expense route (spec: .claude/specs/08-edit-expense.md).

``app`` is imported inside the ``client`` fixture, never at module scope:
``app.py`` runs ``init_db()``/``seed_db()`` on import, so a top-level import
would create a real ``spendly.db`` in the project root before ``fresh_db`` has
pointed the data layer at a temporary file.
"""

import pytest

DEMO_EMAIL = "demo@spendly.com"
DEMO_PASSWORD = "demo123"

AMOUNT_MESSAGE = "Please enter a valid amount."
CATEGORY_MESSAGE = "Please choose a valid category."
DATE_MESSAGE = "Please enter a valid date."
SUCCESS_MESSAGE = "Expense updated."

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


def _session_user_id(client):
    with client.session_transaction() as sess:
        return sess.get("user_id")


def _insert_expense(fresh_db, user_id, **overrides):
    """Insert an expense row directly and return its id."""
    values = {**VALID, **overrides}
    conn = fresh_db.get_db()
    try:
        cursor = conn.execute(
            "INSERT INTO expenses (user_id, amount, category, date, description)"
            " VALUES (?, ?, ?, ?, ?)",
            (
                user_id,
                float(values["amount"]),
                values["category"],
                values["date"],
                values["description"] or None,
            ),
        )
        conn.commit()
        return cursor.lastrowid
    finally:
        conn.close()


def _fetch_expense(fresh_db, expense_id):
    conn = fresh_db.get_db()
    try:
        return conn.execute(
            "SELECT * FROM expenses WHERE id = ?", (expense_id,)
        ).fetchone()
    finally:
        conn.close()


def _post(client, expense_id, **overrides):
    return client.post(
        f"/expenses/{expense_id}/edit", data={**VALID, **overrides}
    )


def _register(client, email="alice@example.com", name="Alice Smith"):
    return client.post(
        "/register",
        data={"name": name, "email": email, "password": "password123"},
    )


# ------------------------------------------------------------------ #
# Access control                                                      #
# ------------------------------------------------------------------ #

def test_get_edit_redirects_when_logged_out(client, fresh_db):
    user_id = _session_user_id(client) or 1
    expense_id = _insert_expense(fresh_db, user_id)

    response = client.get(f"/expenses/{expense_id}/edit")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")


def test_post_edit_redirects_when_logged_out(client, fresh_db):
    user_id = _session_user_id(client) or 1
    expense_id = _insert_expense(fresh_db, user_id, description="Original")

    response = _post(client, expense_id, description="Hacked")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")
    assert _fetch_expense(fresh_db, expense_id)["description"] == "Original"


# ------------------------------------------------------------------ #
# GET                                                                 #
# ------------------------------------------------------------------ #

def test_get_edit_returns_prefilled_form(client, fresh_db):
    _login(client)
    user_id = _session_user_id(client)
    expense_id = _insert_expense(
        fresh_db, user_id, amount="42.50", category="Shopping",
        date="2026-10-05", description="New shoes",
    )

    response = client.get(f"/expenses/{expense_id}/edit")

    assert response.status_code == 200
    body = _body(response)
    assert 'value="42.50"' in body
    assert 'value="2026-10-05"' in body
    assert 'value="New shoes"' in body
    assert 'value="Shopping" selected' in body


def test_get_edit_lists_every_category(client, fresh_db):
    _login(client)
    user_id = _session_user_id(client)
    expense_id = _insert_expense(fresh_db, user_id)

    body = _body(client.get(f"/expenses/{expense_id}/edit"))

    for category in (
        "Food", "Transport", "Bills", "Health",
        "Entertainment", "Shopping", "Other",
    ):
        assert f">{category}<" in body


# ------------------------------------------------------------------ #
# Successful update                                                   #
# ------------------------------------------------------------------ #

def test_valid_post_redirects_to_profile(client, fresh_db):
    _login(client)
    user_id = _session_user_id(client)
    expense_id = _insert_expense(fresh_db, user_id)

    response = _post(client, expense_id, amount="30.00")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/profile")


def test_valid_post_shows_flash(client, fresh_db):
    _login(client)
    user_id = _session_user_id(client)
    expense_id = _insert_expense(fresh_db, user_id)

    _post(client, expense_id, category="Health")

    body = _body(client.get("/profile"))
    assert SUCCESS_MESSAGE in body


def test_valid_post_updates_row(client, fresh_db):
    _login(client)
    user_id = _session_user_id(client)
    expense_id = _insert_expense(fresh_db, user_id)
    original = _fetch_expense(fresh_db, expense_id)

    _post(
        client, expense_id,
        amount="55.75", category="Transport",
        date="2026-09-09", description="Train pass",
    )

    row = _fetch_expense(fresh_db, expense_id)
    assert row["amount"] == pytest.approx(55.75)
    assert row["category"] == "Transport"
    assert row["date"] == "2026-09-09"
    assert row["description"] == "Train pass"
    # Ownership and identity never change.
    assert row["user_id"] == original["user_id"]
    assert row["id"] == expense_id


def test_category_change_updates_profile_breakdown(client, fresh_db):
    _login(client)
    user_id = _session_user_id(client)
    # A far-future date guarantees this row lands in the profile's recent list
    # regardless of when the suite runs relative to the seeded expenses.
    expense_id = _insert_expense(
        fresh_db, user_id, amount="100.00", category="Food", date="2099-01-01"
    )

    _post(client, expense_id, amount="100.00", category="Health",
          date="2099-01-01")

    # The stored row changed category, and the profile page renders its badge
    # as Health. (Other "cat-food" badges may still appear from seeded rows.)
    assert _fetch_expense(fresh_db, expense_id)["category"] == "Health"
    body = _body(client.get("/profile"))
    assert 'class="badge cat-health"' in body
    assert "$100.00" in body


def test_empty_description_stored_as_null(client, fresh_db):
    _login(client)
    user_id = _session_user_id(client)
    expense_id = _insert_expense(fresh_db, user_id, description="Keep me")

    _post(client, expense_id, description="")

    assert _fetch_expense(fresh_db, expense_id)["description"] is None


def test_profile_row_links_to_edit(client, fresh_db):
    _login(client)
    user_id = _session_user_id(client)
    expense_id = _insert_expense(fresh_db, user_id)

    body = _body(client.get("/profile"))

    assert f'href="/expenses/{expense_id}/edit"' in body


# ------------------------------------------------------------------ #
# Not found / ownership                                               #
# ------------------------------------------------------------------ #

def test_get_missing_expense_returns_404(client):
    _login(client)

    response = client.get("/expenses/999999/edit")

    assert response.status_code == 404


def test_post_missing_expense_returns_404(client):
    _login(client)

    response = client.post("/expenses/999999/edit", data=VALID)

    assert response.status_code == 404


def test_cannot_edit_another_users_expense(client, fresh_db):
    # Create Alice's account and an expense owned by her.
    _register(client)
    client.get("/logout")
    _login(client, "alice@example.com", "password123")
    alice_id = _session_user_id(client)
    alice_expense = _insert_expense(fresh_db, alice_id, description="Alice only")

    # Sign back in as the demo user and try to reach Alice's expense.
    client.get("/logout")
    _login(client)
    assert _session_user_id(client) != alice_id

    assert client.get(f"/expenses/{alice_expense}/edit").status_code == 404

    response = client.post(
        f"/expenses/{alice_expense}/edit",
        data={**VALID, "description": "Tampered"},
    )
    assert response.status_code == 404
    # Alice's row is untouched.
    assert _fetch_expense(fresh_db, alice_expense)["description"] == "Alice only"


# ------------------------------------------------------------------ #
# Validation errors                                                   #
# ------------------------------------------------------------------ #

@pytest.mark.parametrize("amount", ["", "0", "-5", "abc"])
def test_invalid_amount_shows_error_and_updates_nothing(
    client, fresh_db, amount
):
    _login(client)
    user_id = _session_user_id(client)
    expense_id = _insert_expense(fresh_db, user_id)
    before = _fetch_expense(fresh_db, expense_id)

    response = _post(client, expense_id, amount=amount)

    assert response.status_code == 400
    assert AMOUNT_MESSAGE in _body(response)
    after = _fetch_expense(fresh_db, expense_id)
    assert after["amount"] == before["amount"]


def test_forged_category_shows_error_and_updates_nothing(client, fresh_db):
    _login(client)
    user_id = _session_user_id(client)
    expense_id = _insert_expense(fresh_db, user_id)
    before = _fetch_expense(fresh_db, expense_id)

    response = _post(client, expense_id, category="Groceries")

    assert response.status_code == 400
    assert CATEGORY_MESSAGE in _body(response)
    assert _fetch_expense(fresh_db, expense_id)["category"] == before["category"]


@pytest.mark.parametrize("date", ["", "not-a-date", "2026-13-45"])
def test_invalid_date_shows_error_and_updates_nothing(client, fresh_db, date):
    _login(client)
    user_id = _session_user_id(client)
    expense_id = _insert_expense(fresh_db, user_id)
    before = _fetch_expense(fresh_db, expense_id)

    response = _post(client, expense_id, date=date)

    assert response.status_code == 400
    assert DATE_MESSAGE in _body(response)
    assert _fetch_expense(fresh_db, expense_id)["date"] == before["date"]


def test_error_rerenders_with_submitted_values(client, fresh_db):
    _login(client)
    user_id = _session_user_id(client)
    expense_id = _insert_expense(fresh_db, user_id)

    body = _body(
        _post(
            client, expense_id,
            amount="abc", category="Shopping", description="Kept note",
        )
    )

    assert 'value="abc"' in body
    assert 'value="2026-11-20"' in body
    assert 'value="Kept note"' in body
    assert 'value="Shopping" selected' in body
