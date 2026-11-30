"""Tests for the Step 2 registration route (spec: .claude/specs/02-registration.md).

``app`` is imported inside the fixtures, never at module scope: ``app.py`` runs
``init_db()``/``seed_db()`` on import, so a top-level import would create a real
``spendly.db`` in the project root before ``fresh_db`` has pointed the data layer
at a temporary file.
"""

import pytest
from werkzeug.security import check_password_hash

VALID = {
    "name": "Alice Smith",
    "email": "alice@example.com",
    "password": "password123",
}

DUPLICATE_MESSAGE = "An account with that email already exists."
NAME_MESSAGE = "Please enter your name."
EMAIL_MESSAGE = "Please enter a valid email address."
PASSWORD_MESSAGE = "Password must be at least 8 characters."
SUCCESS_MESSAGE = "Account created — please sign in."


# ------------------------------------------------------------------ #
# Fixtures and helpers                                                #
# ------------------------------------------------------------------ #

@pytest.fixture
def client(fresh_db):
    """A test client whose requests hit the temporary database."""
    import app as app_module  # imported here so DB_NAME is already patched

    fresh_db.seed_db()  # idempotent: makes the demo user's presence deterministic
    app_module.app.config["TESTING"] = True
    return app_module.app.test_client()


def _post(client, **overrides):
    return client.post("/register", data={**VALID, **overrides})


def _user_count(fresh_db):
    conn = fresh_db.get_db()
    try:
        return conn.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"]
    finally:
        conn.close()


def _user(fresh_db, email):
    conn = fresh_db.get_db()
    try:
        return conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
    finally:
        conn.close()


def _body(response):
    return response.get_data(as_text=True)


# ------------------------------------------------------------------ #
# GET                                                                 #
# ------------------------------------------------------------------ #

def test_get_register_returns_200(client):
    response = client.get("/register")

    assert response.status_code == 200
    assert 'name="password"' in _body(response)


def test_get_register_password_has_minlength(client):
    assert 'minlength="8"' in _body(client.get("/register"))


# ------------------------------------------------------------------ #
# Successful registration                                             #
# ------------------------------------------------------------------ #

def test_valid_registration_redirects_to_login(client):
    response = _post(client)

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")


def test_success_message_shown_once_then_cleared(client):
    response = client.post("/register", data=VALID, follow_redirects=True)
    assert SUCCESS_MESSAGE in _body(response)

    assert SUCCESS_MESSAGE not in _body(client.get("/login"))


def test_user_row_is_created_with_normalised_values(client, fresh_db):
    before = _user_count(fresh_db)

    response = _post(client, name="  Alice Smith  ", email="  Alice@Example.COM ")

    assert response.status_code == 302
    assert _user_count(fresh_db) == before + 1

    user = _user(fresh_db, "alice@example.com")
    assert user is not None
    assert user["name"] == "Alice Smith"


def test_password_is_stored_hashed(client, fresh_db):
    _post(client)

    user = _user(fresh_db, "alice@example.com")
    assert user["password_hash"] != VALID["password"]
    assert check_password_hash(user["password_hash"], VALID["password"])


def test_password_of_exactly_eight_characters_is_accepted(client):
    assert _post(client, password="12345678").status_code == 302


# ------------------------------------------------------------------ #
# Duplicate emails                                                    #
# ------------------------------------------------------------------ #

def test_duplicate_seeded_email_is_rejected(client, fresh_db):
    before = _user_count(fresh_db)

    response = _post(client, email="demo@spendly.com")

    assert response.status_code == 400
    assert DUPLICATE_MESSAGE in _body(response)
    assert _user_count(fresh_db) == before


def test_duplicate_seeded_email_in_different_case_is_rejected(client, fresh_db):
    before = _user_count(fresh_db)

    response = _post(client, email="DEMO@Spendly.com")

    assert response.status_code == 400
    assert DUPLICATE_MESSAGE in _body(response)
    assert _user_count(fresh_db) == before


def test_registering_twice_with_same_email_creates_one_row(client, fresh_db):
    assert _post(client, email="bob@example.com").status_code == 302
    before = _user_count(fresh_db)

    response = _post(client, email="BOB@example.com")

    assert response.status_code == 400
    assert DUPLICATE_MESSAGE in _body(response)
    assert _user_count(fresh_db) == before
    assert _user(fresh_db, "bob@example.com") is not None


# ------------------------------------------------------------------ #
# Validation failures                                                 #
# ------------------------------------------------------------------ #

@pytest.mark.parametrize(
    "overrides, message",
    [
        ({"name": ""}, NAME_MESSAGE),
        ({"name": "   "}, NAME_MESSAGE),
        ({"email": ""}, EMAIL_MESSAGE),
        ({"email": "   "}, EMAIL_MESSAGE),
        ({"email": "alice.example.com"}, EMAIL_MESSAGE),
        ({"email": "alice@example"}, EMAIL_MESSAGE),
        ({"email": "alice.smith@localhost"}, EMAIL_MESSAGE),
        ({"password": ""}, PASSWORD_MESSAGE),
        ({"password": "short12"}, PASSWORD_MESSAGE),
    ],
)
def test_invalid_input_is_rejected(client, fresh_db, overrides, message):
    before = _user_count(fresh_db)

    response = _post(client, **overrides)

    assert response.status_code == 400
    assert message in _body(response)
    assert _user_count(fresh_db) == before


def test_missing_fields_return_validation_error(client):
    response = client.post("/register", data={})

    assert response.status_code == 400
    assert NAME_MESSAGE in _body(response)


# ------------------------------------------------------------------ #
# Repopulation                                                        #
# ------------------------------------------------------------------ #

def test_name_and_email_are_repopulated_after_error(client):
    response = _post(client, name=" Alice ", email="ALICE@Example.com", password="short")

    body = _body(response)
    assert 'value="Alice"' in body
    assert 'value="alice@example.com"' in body


def test_password_is_never_repopulated(client):
    response = _post(client, name="", password="sekrit-pass-1")

    assert response.status_code == 400
    assert "sekrit-pass-1" not in _body(response)


def test_short_password_is_not_repopulated(client):
    response = _post(client, password="short12")

    assert response.status_code == 400
    assert "short12" not in _body(response)


def test_repopulated_name_is_html_escaped(client):
    response = _post(client, name="<script>alert(1)</script>", email="not-an-email")

    body = _body(response)
    assert response.status_code == 400
    assert "<script>alert(1)</script>" not in body
    assert "&lt;script&gt;" in body
