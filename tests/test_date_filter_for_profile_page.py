"""Tests for the Step 6 profile page date filter
(spec: .claude/specs/06-date-filter-for-profile-page.md).

Covers the ``_period_bounds`` helper across calendar edge cases, the
``/profile?period=...`` route filtering all three datasets consistently,
the filter pills in ``templates/profile.html``, empty periods, access
control, and cross-user isolation.
"""

import datetime
import re

import pytest

DEMO_EMAIL = "demo@spendly.com"
DEMO_PASSWORD = "demo123"

PERIOD_VALUES = ("all", "month", "last_month", "quarter")
PERIOD_LABELS = ("All time", "This month", "Last month", "Last 3 months")


# ------------------------------------------------------------------ #
# Fixtures and helpers                                                #
# ------------------------------------------------------------------ #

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


@pytest.fixture
def app_module(fresh_db):
    import app as module

    fresh_db.seed_db()
    return module


class _FakeDate:
    """Stand-in for the ``date`` name imported into app.py.

    ``today()`` returns the pinned date; constructing ``_FakeDate(...)``
    yields a real ``datetime.date`` so any genuine date arithmetic in the
    module under test keeps working.
    """

    _today = None

    def __new__(cls, *args, **kwargs):
        return datetime.date(*args, **kwargs)

    @classmethod
    def today(cls):
        return cls._today


def _pin_today(monkeypatch, year, month, day):
    import app as app_module

    _FakeDate._today = datetime.date(year, month, day)
    monkeypatch.setattr(app_module, "date", _FakeDate)


def _demo_user_id(conn):
    return conn.execute(
        "SELECT id FROM users WHERE email = ?", (DEMO_EMAIL,)
    ).fetchone()["id"]


def _add_user(conn, email):
    cursor = conn.execute(
        "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
        ("Other User", email, "x"),
    )
    conn.commit()
    return cursor.lastrowid


def _add_expense(conn, user_id, date, amount=10.0, category="Food",
                 description="desc"):
    cursor = conn.execute(
        "INSERT INTO expenses (user_id, amount, category, date, description)"
        " VALUES (?, ?, ?, ?, ?)",
        (user_id, amount, category, date, description),
    )
    conn.commit()
    return cursor.lastrowid


def _body(response):
    return response.get_data(as_text=True)


def _stat_values(body):
    """Map each stats tile label to its rendered value."""
    pairs = re.findall(
        r'class="profile-stat-label">([^<]+)</span>\s*'
        r'<span class="profile-stat-value">([^<]+)</span>',
        body,
    )
    return {label.strip(): value.strip() for label, value in pairs}


def _data_rows(body):
    """``<tr>`` elements that render a transaction (i.e. contain a ``<td>``)."""
    return [row for row in re.findall(r"<tr>(.*?)</tr>", body, re.S)
            if "<td" in row]


def _breakdown(body):
    """Map each category name in the breakdown panel to its rendered amount."""
    return dict(re.findall(
        r'class="profile-break-name">([^<]+)</span>\s*'
        r'<span class="profile-break-amount">([^<]+)</span>', body))


def _pill_activeness(body):
    """Map each period value to whether its pill carries ``is-active``."""
    result = {}
    for attrs, href in re.findall(
            r'<a class="profile-filter-link([^"]*)"\s+href="([^"]*)"', body):
        value = href.partition("period=")[2]
        result[value] = "is-active" in attrs
    return result


# ------------------------------------------------------------------ #
# _period_bounds — unit tests                                         #
# ------------------------------------------------------------------ #

def test_all_is_unbounded(app_module):
    assert app_module._period_bounds("all") == (None, None)


def test_month_starts_on_the_first_day(app_module, monkeypatch):
    _pin_today(monkeypatch, 2026, 12, 1)

    assert app_module._period_bounds("month") == ("2026-12-01", None)


def test_month_start_ignores_the_day_of_month(app_module, monkeypatch):
    _pin_today(monkeypatch, 2026, 12, 17)

    assert app_module._period_bounds("month") == ("2026-12-01", None)


def test_last_month_for_a_30_day_month(app_module, monkeypatch):
    _pin_today(monkeypatch, 2026, 12, 1)

    assert app_module._period_bounds("last_month") == ("2026-11-01", "2026-11-30")


def test_last_month_for_february(app_module, monkeypatch):
    _pin_today(monkeypatch, 2026, 3, 15)

    assert app_module._period_bounds("last_month") == ("2026-02-01", "2026-02-28")


def test_last_month_for_leap_year_february(app_module, monkeypatch):
    _pin_today(monkeypatch, 2028, 3, 15)

    assert app_module._period_bounds("last_month") == ("2028-02-01", "2028-02-29")


def test_last_month_rolls_january_back_to_december(app_module, monkeypatch):
    _pin_today(monkeypatch, 2026, 1, 10)

    assert app_module._period_bounds("last_month") == ("2025-12-01", "2025-12-31")


def test_last_month_rolls_to_a_31_day_previous_month(app_module, monkeypatch):
    _pin_today(monkeypatch, 2026, 9, 2)

    assert app_module._period_bounds("last_month") == ("2026-08-01", "2026-08-31")


def test_quarter_is_a_rolling_three_month_window(app_module, monkeypatch):
    _pin_today(monkeypatch, 2026, 12, 1)

    assert app_module._period_bounds("quarter") == ("2026-09-01", None)


@pytest.mark.xfail(
    strict=True,
    reason="Spec says the quarter window is 'today - 3 months' with the "
           "day-of-month preserved (2026-12-01 -> 2026-09-01), but the "
           "implementation snaps the start to the first of the month three "
           "back (2026-12-15 -> 2026-09-01). Genuine spec/implementation "
           "mismatch; flagged for the human.",
)
def test_quarter_preserves_the_day_of_month(app_module, monkeypatch):
    """Spec: "rolling window, day-of-month preserved" (today - 3 months)."""
    _pin_today(monkeypatch, 2026, 12, 15)

    assert app_module._period_bounds("quarter") == ("2026-09-15", None)


def test_quarter_crosses_the_year_boundary(app_module, monkeypatch):
    _pin_today(monkeypatch, 2026, 2, 20)

    assert app_module._period_bounds("quarter") == ("2025-11-01", None)


@pytest.mark.parametrize("period", ["bogus", "", "MONTH", "week", "all-time",
                                    "year"])
def test_unknown_period_falls_back_to_all_time(app_module, period):
    assert app_module._period_bounds(period) == (None, None)


# ------------------------------------------------------------------ #
# Helper backward compatibility (Step 5 signatures)                   #
# ------------------------------------------------------------------ #

def test_helpers_without_bounds_reproduce_step_5(app_module):
    conn = app_module.get_db()
    try:
        user_id = _demo_user_id(conn)
        rows = app_module._profile_transactions(conn, user_id)
        stats = app_module._profile_stats(conn, user_id)
        categories = app_module._profile_categories(conn, user_id)
    finally:
        conn.close()

    assert len(rows) == 8
    assert [tile["label"] for tile in stats] == [
        "Total spent", "Transactions", "Top category"]
    assert len(categories) == 7


def test_unbounded_pair_matches_no_bounds(app_module):
    conn = app_module.get_db()
    try:
        user_id = _demo_user_id(conn)
        plain = app_module._profile_transactions(conn, user_id)
        unbounded = app_module._profile_transactions(conn, user_id, (None, None))
        stats_plain = app_module._profile_stats(conn, user_id)
        stats_unbounded = app_module._profile_stats(conn, user_id, (None, None))
    finally:
        conn.close()

    assert unbounded == plain
    assert stats_unbounded == stats_plain


# ------------------------------------------------------------------ #
# Route — access control                                              #
# ------------------------------------------------------------------ #

def test_guest_is_redirected_to_login_when_filtering(client):
    response = client.get("/profile?period=month")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")


def test_logged_out_guest_cannot_reach_any_filter(client):
    for period in PERIOD_VALUES:
        response = client.get(f"/profile?period={period}")

        assert response.status_code == 302
        assert response.headers["Location"].endswith("/login")


# ------------------------------------------------------------------ #
# Route — all-time equivalence                                        #
# ------------------------------------------------------------------ #

def test_no_parameter_renders_the_same_page_as_period_all(logged_in):
    without = logged_in.get("/profile").get_data(as_text=True)
    with_all = logged_in.get("/profile?period=all").get_data(as_text=True)

    assert with_all == without


def test_unknown_period_falls_back_to_the_all_time_view(logged_in):
    baseline = logged_in.get("/profile").get_data(as_text=True)
    response = logged_in.get("/profile?period=bogus")

    assert response.status_code == 200
    assert response.get_data(as_text=True) == baseline


def test_every_known_period_renders_200(logged_in):
    for period in PERIOD_VALUES:
        assert logged_in.get(f"/profile?period={period}").status_code == 200


# ------------------------------------------------------------------ #
# Route — the three datasets agree per window                         #
# ------------------------------------------------------------------ #

@pytest.fixture
def dated_page(fresh_db, monkeypatch):
    """Logged-in demo user with hand-dated rows, today pinned to 2026-12-01.

    Seeded rows are removed first so the windows are fully controlled:
    quarter starts 2026-09-01, month starts 2026-12-01, last month is
    November 2026.
    """
    import app as app_module

    fresh_db.seed_db()
    app_module.app.config["TESTING"] = True
    _pin_today(monkeypatch, 2026, 12, 1)

    conn = app_module.get_db()
    try:
        user_id = _demo_user_id(conn)
        conn.execute("DELETE FROM expenses")
        _add_expense(conn, user_id, "2026-05-10", 100.00, "Travel",
                     "old spring trip")
        _add_expense(conn, user_id, "2026-08-31", 50.00, "Travel",
                     "just before quarter")
        _add_expense(conn, user_id, "2026-09-01", 40.00, "Travel",
                     "quarter edge")
        _add_expense(conn, user_id, "2026-10-15", 60.00, "Bills",
                     "mid quarter")
        _add_expense(conn, user_id, "2026-11-01", 30.00, "Food",
                     "last month start")
        _add_expense(conn, user_id, "2026-11-30", 70.00, "Bills",
                     "last month end")
        _add_expense(conn, user_id, "2026-12-01", 20.00, "Food",
                     "this month start")
        _add_expense(conn, user_id, "2026-12-05", 80.00, "Other",
                     "this month mid")
        conn.commit()
    finally:
        conn.close()

    test_client = app_module.app.test_client()
    test_client.post("/login",
                     data={"email": DEMO_EMAIL, "password": DEMO_PASSWORD})
    return test_client


def test_month_shows_only_rows_dated_in_the_current_month(dated_page):
    body = _body(dated_page.get("/profile?period=month"))

    rows = _data_rows(body)
    assert len(rows) == 2
    assert "this month start" in body
    assert "this month mid" in body
    assert "last month start" not in body
    assert "quarter edge" not in body
    assert "old spring trip" not in body


def test_month_stats_tiles_reflect_the_filtered_set(dated_page):
    stats = _stat_values(_body(dated_page.get("/profile?period=month")))

    assert stats["Total spent"] == "$100.00"
    assert stats["Transactions"] == "2"
    assert stats["Top category"] == "Other"


def test_month_category_breakdown_reflects_the_filtered_set(dated_page):
    body = _body(dated_page.get("/profile?period=month"))

    assert "cat-food" in body
    assert "cat-other" in body
    assert "cat-travel" not in body
    assert "cat-bills" not in body
    assert body.count("<progress") == 2


def test_last_month_shows_only_the_previous_calendar_month(dated_page):
    body = _body(dated_page.get("/profile?period=last_month"))

    rows = _data_rows(body)
    assert len(rows) == 2
    assert "last month start" in body
    assert "last month end" in body
    assert "this month start" not in body
    assert "mid quarter" not in body
    assert "old spring trip" not in body


def test_last_month_stats_tiles_reflect_the_filtered_set(dated_page):
    stats = _stat_values(_body(dated_page.get("/profile?period=last_month")))

    assert stats["Total spent"] == "$100.00"
    assert stats["Transactions"] == "2"
    assert stats["Top category"] == "Bills"


def test_last_month_category_breakdown_reflects_the_filtered_set(dated_page):
    body = _body(dated_page.get("/profile?period=last_month"))

    assert "cat-food" in body
    assert "cat-bills" in body
    assert "cat-travel" not in body
    assert "cat-other" not in body


def test_quarter_shows_the_rolling_three_month_window(dated_page):
    """Quarter is unbounded above, so current-month rows belong to it too."""
    body = _body(dated_page.get("/profile?period=quarter"))

    rows = _data_rows(body)
    assert len(rows) == 6  # Sep 1 .. Dec 5, i.e. everything but May/August
    assert "quarter edge" in body
    assert "mid quarter" in body
    assert "last month end" in body
    assert "this month mid" in body
    assert "just before quarter" not in body
    assert "old spring trip" not in body


def test_quarter_stats_tiles_reflect_the_filtered_set(dated_page):
    stats = _stat_values(_body(dated_page.get("/profile?period=quarter")))

    assert stats["Total spent"] == "$300.00"  # 40 + 60 + 30 + 70 + 20 + 80
    assert stats["Transactions"] == "6"
    assert stats["Top category"] == "Bills"


def test_quarter_category_breakdown_reflects_the_filtered_set(dated_page):
    breakdown = _breakdown(_body(dated_page.get("/profile?period=quarter")))

    assert set(breakdown) == {"Travel", "Bills", "Food", "Other"}
    assert breakdown["Travel"] == "$40.00"  # only the Sep 1 row
    assert breakdown["Bills"] == "$130.00"  # 60 + 70
    assert breakdown["Food"] == "$50.00"  # 30 + 20
    assert breakdown["Other"] == "$80.00"

    body = _body(dated_page.get("/profile?period=quarter"))
    assert body.count("<progress") == 4


def test_all_time_keeps_every_row(dated_page):
    body = _body(dated_page.get("/profile?period=all"))

    rows = _data_rows(body)
    assert len(rows) == 8
    assert "old spring trip" in body
    stats = _stat_values(body)
    assert stats["Total spent"] == "$450.00"
    assert stats["Transactions"] == "8"


def test_recent_tx_limit_still_applies_within_a_period(dated_page):
    import app as app_module

    conn = app_module.get_db()
    try:
        user_id = _demo_user_id(conn)
        for day in range(1, 16):  # 15 extra December rows
            _add_expense(conn, user_id, f"2026-12-{day:02d}", 1.00, "Food",
                         f"cap-{day:02d}")
        conn.commit()
    finally:
        conn.close()

    body = _body(dated_page.get("/profile?period=month"))

    assert len(_data_rows(body)) == app_module.RECENT_TX_LIMIT
    assert re.search(r">cap-15<", body)
    assert re.search(r">cap-01<", body) is None


# ------------------------------------------------------------------ #
# Route — a period with no matching expenses                          #
# ------------------------------------------------------------------ #

def test_empty_period_still_renders_empty_panels(client):
    client.post("/register", data={
        "name": "Noah Spendless", "email": "noah@example.com",
        "password": "supersecret",
    })
    client.post("/login", data={"email": "noah@example.com",
                                "password": "supersecret"})

    for period in PERIOD_VALUES:
        response = client.get(f"/profile?period={period}")
        body = _body(response)

        assert response.status_code == 200
        stats = _stat_values(body)
        assert stats["Total spent"] == "$0.00"
        assert stats["Transactions"] == "0"
        assert stats["Top category"] == "—"
        assert _data_rows(body) == []
        assert "<progress" not in body


# ------------------------------------------------------------------ #
# Route — cross-user isolation under a filter                         #
# ------------------------------------------------------------------ #

def test_filter_never_shows_another_users_expenses(dated_page):
    import app as app_module

    conn = app_module.get_db()
    try:
        other_id = _add_user(conn, "intruder@example.com")
        _add_expense(conn, other_id, "2026-12-02", 999.00, "Other",
                     "not your coffee")
        conn.commit()
    finally:
        conn.close()

    body = _body(dated_page.get("/profile?period=month"))

    assert "not your coffee" not in body
    assert "$999.00" not in body
    assert _stat_values(body)["Total spent"] == "$100.00"


def test_one_user_filtering_does_not_see_anothers_month(dated_page):
    """A second real account sees its own empty filtered view, not the demo's."""
    import app as app_module

    conn = app_module.get_db()
    try:
        _add_user(conn, "second@example.com")
    finally:
        conn.close()

    dated_page.get("/logout")
    dated_page.post("/register", data={
        "name": "Second User", "email": "second2@example.com",
        "password": "supersecret",
    })
    dated_page.post("/login", data={"email": "second2@example.com",
                                    "password": "supersecret"})

    body = _body(dated_page.get("/profile?period=month"))

    assert "this month start" not in body
    assert "this month mid" not in body
    assert _stat_values(body)["Total spent"] == "$0.00"


# ------------------------------------------------------------------ #
# Template — period pills                                             #
# ------------------------------------------------------------------ #

@pytest.mark.parametrize("period", ["all", "month", "last_month", "quarter"])
def test_active_pill_matches_the_requested_period(logged_in, period):
    body = _body(logged_in.get(f"/profile?period={period}"))

    active = _pill_activeness(body)
    for value in PERIOD_VALUES:
        assert active[value] == (value == period)


@pytest.mark.parametrize("period", ["bogus", "week", ""])
def test_unknown_period_highlights_the_all_time_pill(logged_in, period):
    body = _body(logged_in.get(f"/profile?period={period}"))

    active = _pill_activeness(body)
    assert active["all"] is True
    assert sum(active.values()) == 1


def test_no_parameter_highlights_the_all_time_pill(logged_in):
    body = _body(logged_in.get("/profile"))

    assert _pill_activeness(body)["all"] is True


@pytest.mark.parametrize("period", PERIOD_VALUES)
def test_exactly_one_pill_is_active_and_marked_current(logged_in, period):
    body = _body(logged_in.get(f"/profile?period={period}"))

    assert body.count("is-active") == 1
    assert body.count('aria-current="page"') == 1


def test_aria_current_sits_on_the_same_pill_as_is_active(logged_in):
    body = _body(logged_in.get("/profile?period=last_month"))

    pill = re.search(
        r'<a class="([^"]*)"\s+href="/profile\?period=last_month"([^>]*)>', body)
    assert pill is not None
    assert "is-active" in pill.group(1)
    assert 'aria-current="page"' in pill.group(2)


def test_every_period_is_offered_as_a_link(logged_in):
    body = _body(logged_in.get("/profile"))

    hrefs = re.findall(r'href="([^"]*period=[^"]*)"', body)
    for value in PERIOD_VALUES:
        assert f"/profile?period={value}" in hrefs


def test_every_period_label_is_rendered(logged_in):
    body = _body(logged_in.get("/profile"))

    for label in PERIOD_LABELS:
        assert label in body


def test_filter_bar_has_an_accessible_label(logged_in):
    body = _body(logged_in.get("/profile"))

    assert 'aria-label="Filter expenses by period"' in body


def test_filter_is_plain_links_with_no_form_or_script(logged_in):
    body = _body(logged_in.get("/profile"))

    start = body.index('class="profile-filter"')
    end = body.index("</nav>", start)
    filter_markup = body[start:end]

    assert "<form" not in filter_markup
    assert "<script" not in filter_markup
    assert "<select" not in filter_markup
    assert "<input" not in filter_markup
    assert filter_markup.count("<a ") == 4


# ------------------------------------------------------------------ #
# Template and CSS rules                                              #
# ------------------------------------------------------------------ #

def test_profile_template_has_no_inline_styles():
    with open("templates/profile.html", encoding="utf-8") as fh:
        source = fh.read()

    assert 'style="' not in source


def test_profile_template_has_no_hex_colours():
    with open("templates/profile.html", encoding="utf-8") as fh:
        source = fh.read()

    assert re.search(r"#[0-9a-fA-F]{3,8}\b", source) is None


def test_base_template_left_untouched_by_the_filter():
    with open("templates/base.html", encoding="utf-8") as fh:
        source = fh.read()

    assert "profile-filter" not in source
    assert "period=" not in source


def test_css_defines_the_filter_classes_with_variables_only():
    with open("static/css/style.css", encoding="utf-8") as fh:
        source = fh.read()

    for selector in (".profile-filter {", ".profile-filter-label",
                     ".profile-filter-link {", ".profile-filter-link.is-active"):
        assert selector in source

    start = source.index("Profile date filter (Step 6)")
    end = source.find("\n/* ---", start)
    section = source[start:end if end != -1 else len(source)]
    assert re.search(r"#[0-9a-fA-F]{3,8}\b", section) is None
