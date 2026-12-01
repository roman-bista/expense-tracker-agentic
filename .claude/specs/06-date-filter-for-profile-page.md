# Spec: Date Filter for Profile Page

## Overview

Step 6 adds the first interactive data feature to Spendly: a date-range filter on the profile page. Today the profile always shows all-time data for the signed-in user. This step adds a small "period" selector above the transactions table offering **This month**, **Last month**, **Last 3 months**, and **All time** (the default). The chosen period is passed as a `?period=` query parameter on `GET /profile`, and all three data helpers (`_profile_transactions`, `_profile_stats`, `_profile_categories`) compute their results over the selected window, so the stats tiles, transaction table, and category breakdown always tell the same story. The filter is implemented entirely server-side with GET semantics — no JavaScript required, and the page stays shareable/bookmarkable per period. This step is a natural precursor to the full expense CRUD steps (add/edit/delete), which will reuse the same date-windowing ideas.

## Depends on

- Step 1: Database setup (`users` and `expenses` tables, `date` stored as `YYYY-MM-DD` TEXT)
- Step 2: Registration
- Step 3: Login and Logout (`session["user_id"]`, `_login_required`)
- Step 4: Profile page design (template layout and CSS final)
- Step 5: Backend routes for profile page (`_profile_transactions`, `_profile_stats`, `_profile_categories` helpers, all taking an open `conn` and `user_id`)

## Routes

No new routes. The existing `GET /profile` route gains an optional query parameter:

- `GET /profile?period=month|last_month|quarter|all` — filters every profile dataset to the selected window — logged-in only
  - `all` (default): no date restriction — identical behaviour to Step 5
  - `month`: `date >= first day of current month`
  - `last_month`: `date >= first day of previous month AND date <= last day of previous month`
  - `quarter`: `date >= (today - 3 months)` — rolling window, day-of-month preserved (e.g. 2026-12-01 → 2026-09-01)

Invalid or unknown `period` values fall back to `all` (never a 400).

## Database changes

No database changes. `expenses.date` is already TEXT in `YYYY-MM-DD`, which compares correctly with lexicographic `>=` / `<=` against computed date strings of the same format.

## Templates

- **Create:** none
- **Modify:** `templates/profile.html` — add a period filter bar above the stats section (before `.profile-stats`), structured as:
  - A labelled group of links (one per period) styled as pill toggles — no `<form>`, no JS: each link is `href="/profile?period=<value>"`, preserving GET semantics
  - The active period's link gets class `is-active` (and `aria-current="page"`) so it can be highlighted purely via CSS
  - `base.html` and every other template stay untouched

## Files to change

- `app.py`:
  - Add a module-level `PERIODS` mapping (label + SQL bounds builder) used by the profile view
  - Add a `_period_bounds(period)` helper: returns `(start_date, end_date)` as `YYYY-MM-DD` strings, where `end_date` is `None` for unbounded windows; use `datetime.date.today()` for "now" so it can be monkeypatched in tests
  - Update `_profile_transactions`, `_profile_stats`, `_profile_categories` to accept an optional `bounds=(start, end)` argument and add the corresponding `AND date >= ?` / `AND date <= ?` clauses (bounds `(None, None)` reproduce the existing SQL exactly)
  - Update the `profile()` view: read `request.args.get("period", "all")`, normalise invalid values to `all`, compute bounds once, pass them to all three helpers, and pass the selected period + period choices to the template
- `templates/profile.html`: period filter bar as described above
- `static/css/style.css`: append a small `Profile date filter` section (`.profile-filter`, `.profile-filter-label`, `.profile-filter-link`, `.profile-filter-link.is-active`) using only existing CSS variables
- `tests/test_profile.py`: extend with tests that request `/profile?period=...` (see Definition of done)

## Files to create

No new files.

## Queries to implement

All queries remain parameterised. `uid` = `session["user_id"]`; `start` / `end` come from `_period_bounds` and may be `None`.

Build the WHERE clause from fixed fragments — never string-format the values in:

```sql
-- base (Step 5)            WHERE user_id = ?
-- with start bound         WHERE user_id = ? AND date >= ?
-- with end bound           WHERE user_id = ? AND date >= ? AND date <= ?
```

Examples of computed bounds (as `YYYY-MM-DD` strings):

| period       | start               | end        |
|--------------|---------------------|------------|
| `all`        | `None`              | `None`     |
| `month`      | `2026-12-01`        | `None`     |
| `last_month` | `2026-11-01`        | `2026-11-30` |
| `quarter`    | `2026-09-01`        | `None`     |

`_period_bounds("last_month")` must be correct across year boundaries (December → November, January → December of the previous year) and for shorter/longer months (use `calendar.monthrange` rather than hand-written day counts).

All other SQL (aggregations, ordering, LIMIT) is unchanged from Step 5. The `RECENT_TX_LIMIT` of 10 still applies per period.

## New dependencies

No new dependencies. (`calendar` is stdlib.)

## Rules for implementation

- No SQLAlchemy or ORMs — use raw `sqlite3` via `get_db()` only
- Parameterised queries only — never interpolate `period`, dates, or user input into SQL strings
- Passwords hashed with `werkzeug` (no auth changes in this step)
- Use CSS variables — never hardcode hex values; reuse `--accent`, `--accent-light`, `--ink`, `--ink-muted`, `--border`, `--paper-card`, `--radius-*`
- All templates extend `base.html`
- No JavaScript — the filter is plain links + a GET query parameter
- Close every DB connection in a `finally` block
- Helper signatures stay backward compatible: `_profile_transactions(conn, user_id)` with no bounds must behave exactly as in Step 5, so the existing Step 5 unit tests keep passing unmodified
- The template context keeps `user`, `stats`, `transactions`, `categories`; new keys `period` (the normalised value) and `periods` (list of `{"value", "label", "active"}`) are additive
- Invalid `period` values must fall back to `all`, not error
- Use `datetime.date.today()` (imported as `date`) inside `_period_bounds` so tests can monkeypatch it; do not use `datetime.now()`
- Do not touch any route other than `/profile`; do not modify `base.html` or any other template

## Definition of done

- [ ] `/profile` with no query parameter renders identically to Step 5 (all-time data) — all existing tests pass unmodified
- [ ] `?period=all` shows the same data as no parameter
- [ ] `?period=month` shows only expenses dated in the current calendar month; stats tiles and category breakdown reflect the same filtered set
- [ ] `?period=last_month` shows only the previous calendar month, with the correct end-of-month day (e.g. Nov 30) and correct behaviour when run in January
- [ ] `?period=quarter` shows expenses from the last 3 months onward (rolling window, e.g. Dec 1 → Sep 1)
- [ ] `?period=bogus` falls back to the all-time view (200, no crash)
- [ ] The active filter pill is visually highlighted and carries `aria-current="page"`; the other pills link to their periods
- [ ] A period with no matching expenses shows `$0.00`, `0` transactions, and empty panels — no crash
- [ ] Filtering is scoped to the logged-in user only (a second user's expenses never appear)
- [ ] A logged-out request to `/profile?period=month` still redirects to `/login`
- [ ] Every selectable period renders date strings computed with `calendar.monthrange` / `date` arithmetic (verified by unit tests on `_period_bounds` for year and month boundaries)
- [ ] `pytest` passes (all existing tests plus the new ones added in this step)
- [ ] `python -c "import app"` succeeds
