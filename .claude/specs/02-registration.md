# Spec: Registration

## Overview

Registration lets a new visitor create a Spendly account. Step 1 delivered the SQLite data layer (`users` and `expenses` tables, `get_db()`), and `templates/register.html` already renders a form that POSTs to `/register` — but the route is GET-only, so submitting it currently fails with 405. This step makes `/register` accept POST, validates the submitted name/email/password, stores the user with a werkzeug-hashed password, and redirects to the sign-in page. Logging in and sessions are deliberately out of scope; they arrive in Step 3 (Login and Logout).

## Depends on

- Step 1 — Database setup (`database/db.py`: `get_db()`, `init_db()`, `users` table with `UNIQUE` email)

## Routes

- GET /register — render the registration form (existing, unchanged behaviour) — public
- POST /register — validate input, create the user, redirect to `/login` on success; re-render `register.html` with an `error` message and HTTP 400 on failure — public

## Database changes

No database changes. The existing `users` table (`id`, `name`, `email UNIQUE NOT NULL`, `password_hash`, `created_at`) already covers everything registration needs.

## Templates

- Create: none
- Modify:
  - `templates/register.html` — repopulate the `name` and `email` inputs with the previously submitted values when the form is re-rendered after an error (`value="{{ name or '' }}"`, `value="{{ email or '' }}"`). Never repopulate the password. Add `minlength="8"` to the password input to match the server-side rule.
  - `templates/login.html` — show a one-time success message ("Account created — please sign in.") after a redirect from registration, using Flask `flash()` / `get_flashed_messages()`.

## Files to change

- `app.py` — `register()` accepts `GET` and `POST`; set `app.secret_key` (needed for `flash`); add the validation + insert logic
- `templates/register.html` — preserve submitted name/email, `minlength` on password
- `templates/login.html` — render flashed success message
- `static/css/style.css` — add an `.auth-success` style (mirroring `.auth-error`, using `--accent` / `--accent-light`) only if no suitable class exists

## Files to create

- `tests/test_register.py` — pytest tests covering the definition of done below (use a temporary database file, not `spendly.db`)

## New dependencies

No new dependencies. `werkzeug` ships with Flask.

## Rules for implementation

- No SQLAlchemy or ORMs
- Parameterised queries only
- Passwords hashed with werkzeug (`generate_password_hash`); never store or log the plain password
- Use CSS variables — never hardcode hex values
- All templates extend base.html
- Use `get_db()` from `database/db.py`; close the connection in a `finally` block (matching the Step 1 pattern)
- Normalise email: `.strip().lower()` before validation and storage; strip whitespace from `name`
- Validation rules (server side — do not rely on HTML `required`):
  - name, email, password all required
  - email must contain `@` and a `.` after it (simple check; no new library)
  - password at least 8 characters
- Detect duplicate email by catching `sqlite3.IntegrityError` on insert (the `UNIQUE` constraint is the source of truth), and show "An account with that email already exists."
- On success use Post/Redirect/Get: `redirect(url_for("login"))`, not `render_template`
- Read `app.secret_key` from an environment variable with a dev fallback (e.g. `os.environ.get("SECRET_KEY", "dev")`)
- Do not implement login, sessions, or `/logout` — those belong to Step 3
- Do not touch unrelated routes, templates, or styles

## Definition of done

- [ ] `GET /register` renders the form with HTTP 200
- [ ] Submitting a valid name, email, and 8+ character password redirects to `/login`
- [ ] The login page then shows "Account created — please sign in." once; refreshing it clears the message
- [ ] A new row exists in `users` with the submitted name and lowercased email
- [ ] The stored `password_hash` is not the plain password and `check_password_hash` verifies it
- [ ] Registering again with the same email (including different letter case, e.g. `DEMO@spendly.com`) re-renders the form with "An account with that email already exists." and creates no new row
- [ ] Submitting an empty name, an invalid email, or a password under 8 characters re-renders the form with a specific error message and HTTP 400
- [ ] After an error, the name and email fields keep their submitted values and the password field is empty
- [ ] `pytest` passes, including the new `tests/test_register.py`
