# Spec: Add Expense

## Overview

Step 7 adds the first write operation to Spendly: creating an expense. Until now, every expense in the database came from the seed script. This step replaces the `/expenses/add` placeholder with a real logged-in-only page containing a form (amount, category, date, description) that POSTs to the same URL and inserts a row into the existing `expenses` table, scoped to `session["user_id"]`. After a successful save the user is redirected to `/profile`, where the new expense immediately appears in the stats tiles, transaction table, and category breakdown — making the profile page's data pipeline visibly come to life. The form is a plain server-rendered POST (the same pattern as `/register` and `/login`): client-side validation only via HTML attributes, server-side validation with friendly flash errors, and no JavaScript.

## Depends on

- Step 1: Database setup (`expenses` table with `user_id`, `amount`, `category`, `date` (YYYY-MM-DD TEXT), `description`; `CATEGORIES` tuple in `database/db.py`)
- Step 2: Registration
- Step 3: Login and Logout (`session["user_id"]`, `_login_required` decorator, flash messages)
- Steps 5–6: Profile page backend and date filter (`/profile` is the redirect target and shows the inserted expense)

## Routes

- `GET /expenses/add` — render the add-expense form — logged-in only (`@_login_required`)
- `POST /expenses/add` — validate and insert the expense, then redirect to `/profile` — logged-in only

The current GET-only placeholder is replaced entirely. Logged-out users are redirected to `/login` by `_login_required` (existing behaviour of the decorator).

## Database changes

No database changes. The existing `expenses` table already stores exactly what this form captures:

| form field   | column        | stored as                  |
|--------------|---------------|----------------------------|
| amount       | `amount`      | REAL                       |
| category     | `category`    | TEXT (from fixed list)     |
| date         | `date`        | TEXT `YYYY-MM-DD`          |
| description  | `description` | TEXT (nullable, optional)  |
| (session)    | `user_id`     | INTEGER, from `session["user_id"]` |

Insert query:

```sql
INSERT INTO expenses (user_id, amount, category, date, description)
VALUES (?, ?, ?, ?, ?)
```

## Templates

- **Create:** `templates/add_expense.html` — new page extending `base.html`, structured like `register.html`: a centred form card (reuse the existing `auth-section` / `auth-container` / `auth-card` / `form-group` / `form-input` / `btn-submit` classes) with:
  - `error` flash/error block at the top (same pattern as the `auth-error` block in `register.html`)
  - **Amount** — `<input type="number" step="0.01" min="0.01">`, required, prefilled with submitted `amount` on error
  - **Category** — `<select>` with one `<option>` per entry of `CATEGORIES` (passed from the view), required; selected via `is_selected` flag from the view
  - **Date** — `<input type="date">`, required, prefilled with submitted `date` on error; no `max` attribute (past dates are the normal case, but future dates are not blocked)
  - **Description** — `<input type="text">` (optional, no `required`)
  - Submit button labelled "Add expense"
  - `<title>` block: "Add expense — Spendly"
- **Modify:** `templates/profile.html` — add an "Add expense" link/button near the top of the page (e.g. beside the period filter or above the stats section) pointing at `{{ url_for('add_expense') }}`, so users have a discoverable entry point. No other changes.

## Files to change

- `app.py`:
  - Add a `_validate_expense(amount_text, category, date_text)` helper returning an error message or `None`, validating: amount is present, parses as a float, is > 0; category is one of `CATEGORIES`; date is present and parses as `YYYY-MM-DD`
  - Replace the `add_expense()` placeholder with a GET/POST handler per the Routes section (GET renders the form; POST validates, inserts with parameterised SQL, commits, flashes "Expense added.", and redirects to `/profile`; on validation error re-renders the form with 400, the submitted values, and the error message)
  - A valid `description` is stored as the stripped text; an empty description is stored as `NULL` (so the existing `row["description"] or ""` handling on the profile stays correct)
- `templates/add_expense.html`: created as described above
- `templates/profile.html`: add the "Add expense" link
- `static/css/style.css`: append a small section only if the reused `auth-*` classes need a page-specific tweak (e.g. a two-column grid for amount + date); use only existing CSS variables — no new hardcoded hex values
- `tests/test_add_expense.py`: new tests (see Definition of done)

## Files to create

- `templates/add_expense.html`
- `tests/test_add_expense.py`

## New dependencies

No new dependencies.

## Rules for implementation

- No SQLAlchemy or ORMs — use raw `sqlite3` via `get_db()` only
- Parameterised queries only — never interpolate form values into SQL
- Passwords hashed with `werkzeug` (no auth changes in this step)
- Use CSS variables — never hardcode hex values; reuse `--accent`, `--danger`, `--border`, `--paper-card`, `--ink-muted`, `--radius-*`
- All templates extend `base.html`
- `@_login_required` on both GET and POST handlers
- Close the DB connection in a `finally` block
- Category choices must come from `database.db.CATEGORIES` (import it in `app.py`) — never hardcode the list in the route or template
- Re-derive the category list for the template on every render (both GET and the error path of POST), with an `is_selected` flag per option so re-rendering after an error preserves the user's choice
- Store the date exactly as submitted (`YYYY-MM-DD` string from `<input type="date">`) — no timezone conversion
- On success use the POST-redirect-GET pattern: `redirect(url_for("profile"))` after `conn.commit()`
- Keep the existing helper/route style: lowercase snake_case function name `add_expense`, `render_template` for the page
- Do not touch `/expenses/<id>/edit`, `/expenses/<id>/delete`, or any other route; `base.html` stays unchanged
- No JavaScript — validation is HTML attributes + server-side checks
- Scope strictly to this step: do not refactor the profile helpers

## Definition of done

- [ ] Logged in, visiting `/expenses/add` shows the form with amount, category (all 7 categories from `CATEGORIES`), date, and optional description fields
- [ ] Submitting a valid expense redirects to `/profile` with a confirmation flash message
- [ ] The new expense appears on `/profile`: counted in "Total spent" and "Transactions", listed newest-first (or grouped by its date), and its category appears in the breakdown with the right percent
- [ ] A logged-out request to `GET /expenses/add` redirects to `/login`
- [ ] A logged-out POST to `/expenses/add` redirects to `/login` and inserts nothing
- [ ] Submitting an empty amount shows an error message and re-renders the form (no row inserted)
- [ ] Submitting a non-numeric or ≤ 0 amount shows an error message (no row inserted)
- [ ] Submitting a category not in `CATEGORIES` (e.g. a forged POST value) shows an error message (no row inserted)
- [ ] Submitting an invalid date (e.g. `2026-13-45` or `not-a-date`) shows an error message (no row inserted)
- [ ] On a validation error the form is re-rendered with the previously entered values preserved (including the selected category)
- [ ] Submitting with description left empty stores `NULL` in `expenses.description`, and the profile table shows an empty cell for it
- [ ] Two logged-in users can each add expenses; each sees only their own rows on `/profile`
- [ ] `pytest` passes (all existing tests plus the new `tests/test_add_expense.py`)
- [ ] `python -c "import app"` succeeds
