"""Tests for the Step 3 login/logout routes (spec: .claude/specs/03-login-and-logout.md).

``app`` is imported inside the fixtures, never at module scope: ``app.py`` runs
``init_db()``/``seed_db()`` on import, so a top-level import would create a real
``spendly.db`` in the project root before ``fresh_db`` has pointed the data layer
at a temporary file.
"""

import pytest

INVALID_MESSAGE = "Invalid email or password."
LOGGED_OUT_MESSAGE = "You have been signed out."

DEMO_EMAIL = "demo@spendly.com"
DEMO_PASSWORD = "demo123"

VALID_LOGIN = {"email": DEMO_EMAIL, "password": DEMO_PASSWORD}

REGISTERED = {
    "name": "Alice Smith",
    "email": "alice@example.com",
    "password": "password123",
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


def _post_login(client, **overrides):
    return client.post("/login", data={**VALID_LOGIN, **overrides})


def _body(response):
    return response.get_data(as_text=True)


def _session_user_id(client):
    with client.session_transaction() as sess:
        return sess.get("user_id")


# ------------------------------------------------------------------ #
# GET                                                                 #
# ------------------------------------------------------------------ #

def test_get_login_returns_200(client):
    response = client.get("/login")

    assert response.status_code == 200
    assert 'name="password"' in _body(response)


def test_get_login_shows_guest_navbar(client):
    body = _body(client.get("/login"))

    assert "Sign in" in body
    assert "Get started" in body


# ------------------------------------------------------------------ #
# Successful login                                                    #
# ------------------------------------------------------------------ #

def test_valid_credentials_redirect_to_profile(client):
    response = _post_login(client)

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/profile")


def test_profile_page_renders_for_logged_in_user(client):
    client.post("/login", data=VALID_LOGIN, follow_redirects=True)

    response = client.get("/profile")
    assert response.status_code == 200
    assert "Demo User" in _body(response)
    assert "demo@spendly.com" in _body(response)


def test_session_holds_only_identity(client):
    _post_login(client)

    with client.session_transaction() as sess:
        assert sess["user_id"]
        assert sess["name"] == "Demo User"
        assert DEMO_PASSWORD not in sess.values()


def test_email_is_matched_case_insensitively(client):
    response = _post_login(client, email="DEMO@Spendly.com")

    assert response.status_code == 302
    assert _session_user_id(client)


def test_surrounding_whitespace_in_email_is_ignored(client):
    assert _post_login(client, email="  demo@spendly.com  ").status_code == 302


def test_registered_user_can_log_in(client):
    client.post("/register", data=REGISTERED)

    response = client.post(
        "/login",
        data={"email": REGISTERED["email"], "password": REGISTERED["password"]},
    )

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/profile")


def test_logged_in_navbar_shows_sign_out(client):
    client.post("/login", data=VALID_LOGIN, follow_redirects=True)

    body = _body(client.get("/"))
    assert "Sign out" in body
    assert "Get started" not in body


# ------------------------------------------------------------------ #
# Failed login                                                        #
# ------------------------------------------------------------------ #

@pytest.mark.parametrize(
    "overrides",
    [
        {"password": "wrong-password"},
        {"password": ""},
        {"email": "nobody@spendly.com"},
        {"email": ""},
    ],
)
def test_bad_credentials_are_rejected(client, overrides):
    response = _post_login(client, **overrides)

    assert response.status_code == 400
    assert INVALID_MESSAGE in _body(response)
    assert _session_user_id(client) is None


def test_unknown_email_does_not_reveal_account_existence(client):
    unknown = _body(_post_login(client, email="nobody@spendly.com"))
    wrong_password = _body(_post_login(client, password="wrong-password"))

    assert unknown.count(INVALID_MESSAGE) == wrong_password.count(INVALID_MESSAGE)


def test_email_is_repopulated_after_failure(client):
    response = _post_login(client, email="DEMO@Spendly.com", password="wrong")

    assert 'value="demo@spendly.com"' in _body(response)


def test_password_is_never_repopulated(client):
    response = _post_login(client, password="sekrit-pass-1")

    assert response.status_code == 400
    assert "sekrit-pass-1" not in _body(response)


def test_failed_login_cannot_overwrite_an_existing_session(client):
    """A failed re-authentication must not impersonate the other account.

    It also must not silently log the visitor out, so the original session stays.
    """
    client.post("/login", data=VALID_LOGIN)
    original = _session_user_id(client)
    assert original

    response = client.post("/login", data={"email": DEMO_EMAIL, "password": "wrong"})

    assert response.status_code == 400
    assert _session_user_id(client) == original


# ------------------------------------------------------------------ #
# Access control                                                      #
# ------------------------------------------------------------------ #

def test_profile_requires_login(client):
    response = client.get("/profile")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")


def test_guest_navbar_has_no_sign_out(client):
    assert "Sign out" not in _body(client.get("/"))


# ------------------------------------------------------------------ #
# Logout                                                              #
# ------------------------------------------------------------------ #

def test_logout_redirects_to_landing(client):
    client.post("/login", data=VALID_LOGIN)

    response = client.get("/logout")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/")


def test_logout_clears_the_session(client):
    client.post("/login", data=VALID_LOGIN)
    client.get("/logout")

    assert _session_user_id(client) is None


def test_profile_is_blocked_again_after_logout(client):
    client.post("/login", data=VALID_LOGIN)
    client.get("/logout")

    response = client.get("/profile")
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")


def test_logout_shows_flash_message_once(client):
    client.post("/login", data=VALID_LOGIN)

    response = client.get("/logout", follow_redirects=True)
    assert LOGGED_OUT_MESSAGE in _body(response)

    assert LOGGED_OUT_MESSAGE not in _body(client.get("/"))


def test_logout_when_signed_out_is_harmless(client):
    response = client.get("/logout", follow_redirects=False)

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/")
