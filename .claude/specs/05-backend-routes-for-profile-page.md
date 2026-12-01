# Spec: Backend Routes for Profile Page

## Overview

Step 5 replaces every hardcoded `PROFILE_*` constant in `app.py` with real SQLite queries against the `users` and `expenses` tables. The profile page already exists and renders correctly (Step 4); this step wires it to the authenticated user's actual data. The `/profile` route will query the database using `session["user_id"]`, compute summary stats (total spent, transaction count, top category) and category breakdown on the server, and pass live data to the same `profile.html` template — no template changes required. The hardcoded constants are removed entirely.

## Depends on

- Step 1: Database setup (`get_db()`, `users` and `expenses` tables)
- Step 2: Registration (users exist with real rows in `users`)
- Step 3: Login and Logout (session holds `user_id`; `_login_required` decorator in place)
- Step 4: Profile page design (template and CSS already final)

## Routes

- `GET /profile` — replace hardcoded data with live DB queries for the authenticated user — logged-in only

No new routes are added.

## Database changes

No database changes. The existing `users` and `expenses` tables fully cover what this step needs.

## Templates

- **Create:** none
- **Modify:** none — `profile.html` already accepts the same context keys (`user`, `stats`, `transactions`, `categories`); the shape of these values stays identical, only the source changes.

## Files to change

- `app.py`:
  - Remove the `PROFILE_USER`, `PROFILE_STATS`, `PROFILE_TRANSACTIONS`, and `PROFILE_CATEGORIES` constants
  - Rewrite the `profile()` view to open a DB connection and run the queries below, then pass results to `render_template`
  - Close the connection in a `finally` block
- `tests/test_profile.py`:
  - Existing tests cover the hardcoded design contract; extend the file with new tests that verify live data (see Definition of done)

## Files to create

No new files.

## Queries to implement

All queries are parameterised; `uid` is `session["user_id"]`.

**User card**
```sql
SELECT name, email, created_at FROM users WHERE id = ?
```
Format `created_at` (ISO datetime string) as "Month D, YYYY" for `member_since`.
Derive `initials` from the first letter of each space-separated word in `name` (up to two letters, uppercased).

**Transactions (recent first, up to 10)**
```sql
SELECT date, description, category, amount
FROM expenses
WHERE user_id = ?
ORDER BY date DESC, id DESC
LIMIT 10
```
Format `date` (YYYY-MM-DD) as "Mon DD, YYYY" for display.

**Summary stats**
```sql
SELECT
    COALESCE(SUM(amount), 0.0)  AS total,
    COUNT(*)                     AS tx_count,
    category                     AS top_cat
FROM expenses
WHERE user_id = ?
GROUP BY category
ORDER BY SUM(amount) DESC
LIMIT 1
```
If the user has no expenses, `total` = `$0.00`, `tx_count` = `0`, `top_cat` = `—`.
Compute overall `total` and `tx_count` with a separate `SELECT SUM(amount), COUNT(*) FROM expenses WHERE user_id = ?`.

**Category breakdown**
```sql
SELECT category, SUM(amount) AS cat_total
FROM expenses
WHERE user_id = ?
GROUP BY category
ORDER BY cat_total DESC
```
Compute `percent` for each row as `round(cat_total / grand_total * 100, 1)` (guard against division by zero).

## New dependencies

No new dependencies.

## Rules for implementation

- No SQLAlchemy or ORMs — use raw `sqlite3` via `get_db()` only
- Parameterised queries only — never use string formatting in SQL
- Passwords hashed with `werkzeug` (no auth changes in this step)
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- Close every DB connection in a `finally` block
- The template context keys (`user`, `stats`, `transactions`, `categories`) must keep their existing shape so `profile.html` requires zero changes
- `user` dict keys: `initials`, `name`, `email`, `member_since`
- `stats` is an iterable of dicts with `label` and `value` keys (value is a formatted string, e.g. `"$356.24"`)
- `transactions` is an iterable of dicts with `date`, `description`, `category`, `amount` (amount stays a float; template formats it)
- `categories` is an iterable of dicts with `name`, `amount` (float), `percent` (float)
- Do not touch any route other than `/profile`
- Do not modify `profile.html` or `style.css`

## Definition of done

- [ ] Visiting `/profile` while logged in as the demo user shows "Demo User" and `demo@spendly.com` (pulled from the DB, not from a constant)
- [ ] The "Member since" date matches the `created_at` value in the `users` table for the logged-in user
- [ ] "Total spent" stat reflects the actual sum of the demo user's expenses (matches seeded data: `$356.24`)
- [ ] "Transactions" stat shows the correct count (matches seeded data: `8`)
- [ ] "Most frequent" stat shows the category with the highest total spend (matches seeded data: `Bills`)
- [ ] The transaction table lists the demo user's expenses newest-first
- [ ] The category breakdown rows are ordered by spend, largest first
- [ ] `percent` values in the breakdown sum to approximately 100 (within rounding)
- [ ] A second registered user sees only their own data on `/profile` (no cross-user data leakage)
- [ ] A user with no expenses sees `$0.00`, `0` transactions, and an empty table (no crash)
- [ ] The `PROFILE_USER`, `PROFILE_STATS`, `PROFILE_TRANSACTIONS`, and `PROFILE_CATEGORIES` constants are gone from `app.py`
- [ ] `pytest` passes (all existing tests plus any new ones added in this step)
