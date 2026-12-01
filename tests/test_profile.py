"""Tests for the Step 4 profile page (spec: .claude/specs/04-profile-page-design.md).

The page is deliberately hardcoded in this step, so these tests pin the design
contract (sections present, no data leaks) rather than database behaviour.
"""

import re

import pytest

DEMO_EMAIL = "demo@spendly.com"
DEMO_PASSWORD = "demo123"


@pytest.fixture
def client(fresh_db):
    """A test client whose requests hit the temporary database."""
    import app as app_module  # imported here so DB_NAME is already patched

    fresh_db.seed_db()
    app_module.app.config["TESTING"] = True
    return app_module.app.test_client()


@pytest.fixture
def logged_in(client):
    client.post("/login", data={"email": DEMO_EMAIL, "password": DEMO_PASSWORD})
    return client


def _body(response):
    return response.get_data(as_text=True)


# ------------------------------------------------------------------ #
# Access control                                                      #
# ------------------------------------------------------------------ #

def test_profile_redirects_guests_to_login(client):
    response = client.get("/profile")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")


def test_profile_returns_200_when_logged_in(logged_in):
    assert logged_in.get("/profile").status_code == 200


def test_login_page_redirects_logged_in_user_to_profile(logged_in):
    response = logged_in.get("/login")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/profile")


def test_register_page_redirects_logged_in_user_to_profile(logged_in):
    response = logged_in.get("/register")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/profile")


def test_landing_page_still_renders_when_logged_in(logged_in):
    assert logged_in.get("/").status_code == 200


# ------------------------------------------------------------------ #
# Page content                                                        #
# ------------------------------------------------------------------ #

def test_user_card_shows_name_and_email(logged_in):
    body = _body(logged_in.get("/profile"))

    assert "Demo User" in body
    assert DEMO_EMAIL in body
    assert "Member since" in body


def test_three_summary_stats_are_shown(logged_in):
    body = _body(logged_in.get("/profile"))

    for label in ("Total spent", "Transactions", "Top category"):
        assert label in body
    assert "$356.24" in body
    assert "Bills" in body


def test_transaction_table_has_at_least_three_rows(logged_in):
    body = _body(logged_in.get("/profile"))

    assert body.count("<tbody>") == 1
    assert body.count("<tr>") >= 4  # header row + at least three data rows


def test_category_breakdown_has_at_least_three_categories(logged_in):
    body = _body(logged_in.get("/profile"))

    bars = re.findall(r'<progress class="profile-bar', body)
    assert len(bars) >= 3


def test_navbar_shows_logged_in_state(logged_in):
    body = _body(logged_in.get("/profile"))

    assert "Sign out" in body
    assert "Get started" not in body


# ------------------------------------------------------------------ #
# Styling rules                                                       #
# ------------------------------------------------------------------ #

def test_template_contains_no_hex_colours():
    with open("templates/profile.html", encoding="utf-8") as fh:
        source = fh.read()

    assert re.search(r"#[0-9a-fA-F]{3,8}\b", source) is None


def test_template_has_no_inline_styles():
    with open("templates/profile.html", encoding="utf-8") as fh:
        source = fh.read()

    assert 'style="' not in source


def test_page_never_exposes_a_password_hash(logged_in):
    body = _body(logged_in.get("/profile"))

    assert "password_hash" not in body
    assert "pbkdf2:" not in body


# ------------------------------------------------------------------ #
# Live data (Step 5)                                                  #
# ------------------------------------------------------------------ #

def test_hardcoded_profile_constants_are_gone():
    with open("app.py", encoding="utf-8") as fh:
        source = fh.read()

    for name in ("PROFILE_USER", "PROFILE_STATS", "PROFILE_TRANSACTIONS", "PROFILE_CATEGORIES"):
        assert name not in source


def test_second_user_sees_only_their_own_data(client):
    client.post(
        "/register",
        data={"name": "Rita Example", "email": "rita@example.com", "password": "supersecret"},
    )
    client.post("/login", data={"email": "rita@example.com", "password": "supersecret"})

    body = _body(client.get("/profile"))

    assert "Rita Example" in body
    assert "rita@example.com" in body
    assert "demo@spendly.com" not in body
    assert "$0.00" in body
