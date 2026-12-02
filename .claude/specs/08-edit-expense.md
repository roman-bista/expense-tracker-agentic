# Spec: Edit Expense

## Overview

Step 8 completes the expense lifecycle started in Step 7: users can now correct a mistake after saving. The `/expenses/<int:id>/edit` placeholder becomes a logged-in-only GET/POST handler that renders the same form as Add Expense, prefilled with the stored values, and on POST validates and updates the matching row with `UPDATE ... WHERE id = ? AND user_id = ?`. The `user_id` in the WHERE clause is the ownership check: editing (or even probing for) another user's expense id must not reveal or modify it — a foreign or missing id gets a 404. On success the user is redirected back to `/profile` with a confirmation flash, following the same POST-redirect-GET pattern as Add Expense. The form template is shared with Step 7 rather than duplicated, keeping a single source of truth for the amount/category/date/description markup.

## Depends on

- Step 1: Database setup (`expenses` table with `id`, `user_id`, `amount`, `category`, `date`, `description`)
- Step 3: Login and logout (`session["user_id"]`, `_login_required` decorator, flash messages)
- Step 7: Add Expense (`_validate_expense`, `_expense_categories`, `add_expense.html` form — all reused here)

## Routes

- `GET /expenses/<int:id>/edit` — render the edit form prefilled with the expense's current values — logged-in only (`@_login_required`)
- `POST /expenses/<int:id>/edit` — validate and update the expense, then redirect to `/profile` — logged-in only

The current GET-only placeholder is replaced entirely.

Ownership and existence rules (apply to GET and POST identically):
- Expense does not exist, or belongs to another user → `abort(404)` (never a 403; a 403 would confirm the id exists to someone else)
- The lookup is `SELECT ... FROM expenses WHERE id = ? AND user_id = ?` with `session["user_id"]` — a single parameterised query, no separate check-then-update race

## Database changes

No database changes. The `expenses` table already holds everything this step touches.

Update query:

```sql
UPDATE expenses
SET amount = ?, category = ?, date = ?, description = ?
WHERE id = ? AND user_id = ?
```

The `user_id` column itself is never updated — an expense stays with its owner.

## Templates

- **Modify:** `templates/add_expense.html` — generalise into a shared form used by both add and edit:
  - Accepts `title`, `heading`, `submit_label`, `action_url` and `expense` (a dict of `amount`, `category`, `date`, `description`, or `None` for add mode) variables from the view
  - `form action` and `method` come from `action_url`; inputs prefill from `expense` when present, otherwise from the re-render error variables as they do today
  - Submit button label: "Add expense" in add mode, "Save changes" in edit mode
  - Fallback defaults keep Step 7's behaviour intact when rendered from `add_expense`
- **Create:** `templates/edit_expense.html` — thin wrapper extending `base.html` that sets the page `<title>` ("Edit expense — Spendly") and includes the shared form (via Jinja `{% include %}` of the form markup extracted from `add_expense.html`, or by directly extending the shared template) with edit-mode values
- **Modify:** `templates/profile.html` — make each row in the transactions table's description/cell area include an "Edit" link to `{{ url_for('edit_expense', id=row_id) }}` so every expense has a discoverable edit entry point. This requires the transaction query to also return `id` (currently dropped by `_profile_transactions`).

## Files to change

- `app.py`:
  - Replace the `edit_expense(id)` placeholder with a GET/POST handler per the Routes section: lookup scoped to `session["user_id"]`, 404 on miss, GET renders prefilled form, POST re-validates with the existing `_validate_expense`, updates with parameterised SQL, commits, flashes "Expense updated.", redirects to `/profile`; on validation error re-renders with 400, submitted values and the error message
  - Extend `_profile_transactions` to include each row's `id` in its returned dicts (needed for the profile edit links); do not otherwise alter its output
  - Refactor `add_expense` only as needed to pass the new template variables (title/heading/submit_label/action_url/expense) — validation, insert logic, and redirects stay unchanged
- `templates/add_expense.html`: restructured as the shared form described above
- `templates/edit_expense.html`: created as described above
- `templates/profile.html`: add per-row Edit links
- `static/css/style.css`: only if needed for the edit-link styling (e.g. a small muted link inside the transaction table); CSS variables only, no hardcoded hex values
- `tests/test_edit_expense.py`: new tests (see Definition of done)

## Files to create

- `templates/edit_expense.html`
- `tests/test_edit_expense.py`

## New dependencies

No new dependencies.

## Rules for implementation

- No SQLAlchemy or ORMs — use raw `sqlite3` via `get_db()` only
- Parameterised queries only — never interpolate the id, user_id, or form values into SQL
- Passwords hashed with `werkzeug` (no auth changes in this step)
- Use CSS variables — never hardcode hex values
- All templates extend `base.html` (the shared form include itself does not extend anything; only the page templates do)
- `@_login_required` on both GET and POST handlers
- Close the DB connection in a `finally` block
- `abort(404)` for missing or foreign expense ids — from `flask import abort`
- Never update `expenses.user_id`, `expenses.id`, or `expenses.created_at`
- Reuse `_validate_expense` and `_expense_categories` from Step 7 — do not duplicate validation logic
- The category `<select>` in edit mode must come pre-selected to the stored category via the `is_selected` flag
- Description handling mirrors Step 7: stripped text stored as-is, empty stored as `NULL`
- Store the date exactly as submitted (`YYYY-MM-DD` string) — no timezone conversion
- On success use POST-redirect-GET: `redirect(url_for("profile"))` after `conn.commit()`
- Keep helper/route style: lowercase snake_case `edit_expense`, `render_template` for the page
- Do not touch `/expenses/<id>/delete`, auth routes, or the profile helpers beyond adding `id` to `_profile_transactions`' output
- No JavaScript — validation is HTML attributes + server-side checks
- Scope strictly to this step: no delete functionality, no bulk edit, no cancel/undo

## Definition of done

- [ ] Logged in, clicking Edit on a profile transaction row opens `/expenses/<id>/edit` showing the form prefilled with that expense's amount, category, date and description
- [ ] Submitting a valid change redirects to `/profile` with an "Expense updated." flash message and the row shows the new values
- [ ] Changing the category updates the profile's category breakdown percentages accordingly
- [ ] Editing with the description cleared stores `NULL` and the profile table shows an empty cell
- [ ] Requesting the edit page for an id that does not exist returns 404
- [ ] Requesting the edit page (GET or POST) for another user's expense id returns 404 and modifies nothing
- [ ] A logged-out request to `/expenses/<id>/edit` redirects to `/login`
- [ ] A logged-out POST to `/expenses/<id>/edit` redirects to `/login` and updates nothing
- [ ] Submitting an empty, non-numeric, or ≤ 0 amount shows an error message and re-renders the form (row unchanged)
- [ ] Submitting a category not in `CATEGORIES` (forged POST) shows an error message (row unchanged)
- [ ] Submitting an invalid date (e.g. `2026-13-45`) shows an error message (row unchanged)
- [ ] On a validation error the form is re-rendered with the submitted values preserved, including the selected category
- [ ] The Add Expense flow still works end-to-end after the template refactor (renders, validates, inserts, redirects)
- [ ] `pytest` passes (all existing tests plus the new `tests/test_edit_expense.py`)
- [ ] `python -c "import app"` succeeds
