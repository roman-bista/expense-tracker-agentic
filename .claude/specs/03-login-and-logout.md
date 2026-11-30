# Spec: Login and Logout

## Overview

Login and logout turn Spendly from a static site with a registration form into an actual authenticated app. Step 2 made `/register` create users with werkzeug-hashed passwords, and `templates/login.html` already renders a form POSTing to `/login` — but the route is GET-only, so signing in is impossible. This step makes `/login` accept POST, verifies credentials with `check_password_hash`, starts a Flask session holding the user's id, and redirects to a profile placeholder. `/logout` clears the session. The navbar in `base.html` switches between "Sign in / Get started" and a "Sign out" link depending on login state, and protected-route plumbing (`login_required`) arrives now so later steps (profile, expenses) can reuse it.

## Depends on

- Step 1 — Database setup (`get_db()`, `users` table)
- Step 2 — Registration (users exist with hashed `password_hash`; login form and flash messaging already in place)

## Routes

- GET /login — render the sign-in form (existing, unchanged behaviour) — public
- POST /login — verify email + password against `users`, start the session, redirect to the profile placeholder; re-render `login.html` with an `error` message and HTTP 400 on failure — public
- GET /logout — clear the session, flash a goodbye message, redirect to the landing page — logged-in
- GET /profile — placeholder stays "coming in Step 4"; becomes session-aware only insofar as a logged-in user can reach it without error — logged-in (guarded this step)

## Database changes

No database changes. Credential lookup uses the existing `users` table (`email UNIQUE NOT NULL`, `password_hash`).

## Templates

- **Create:** none
- **Modify:**
  - `templates/login.html` — after a failed POST, repopulate the `email` field (`value="{{ email or '' }}"`); never repopulate the password. The `error` / flash blocks already exist.
  - `templates/base.html` — navbar links become conditional: when logged in show a "Sign out" link (`/logout`, styled with the existing `.nav-links` classes) and hide "Sign in" / "Get started"; otherwise show the current links.
  - `templates/landing.html` — no structural change required beyond inheriting the new conditional navbar; only touch it if the sign-in CTA needs a logged-in variant.

## Files to change

- `app.py` — `login()` accepts GET/POST with credential verification and session handling; implement `logout()` (replacing the placeholder); add a `login_required` decorator and apply it to `/profile`; add `session` to the Flask imports
- `templates/login.html` — repopulate email on error
- `templates/base.html` — conditional navbar (logged-in vs guest)
- `static/css/style.css` — only if the "Sign out" link needs a class that doesn't exist yet (use CSS variables, mirroring `.nav-links` styling)

## Files to create

- `tests/test_login.py` — pytest tests covering the definition of done below (temporary database via the `fresh_db` fixture pattern; set `app.secret_key` to a test value and use Flask's `test_client()` with session transactions if needed)

## New dependencies

No new dependencies. `flask.session` and `werkzeug.security.check_password_hash` are already available.

## Rules for implementation

- No SQLAlchemy or ORM
- Parameterised queries only
- Password verification with `werkzeug.security.check_password_hash` — never compare hashes as strings, never store or log plain passwords
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- Use `get_db()` from `database/db.py`; close the connection in a `finally` block
- Normalise email `.strip().lower()` before lookup, matching Step 2
- On login failure show a generic message ("Invalid email or password.") — do not reveal whether the email exists
- Store only `user_id` (and optionally `name`) in `flask.session`; never the password or hash
- `login_required` returns a redirect to `/login` for unauthenticated users (no 401 page this step)
- `/logout` accepts GET only; after clearing the session redirect to `/` with Post/Redirect/Get semantics preserved
- Session cookie is already signed via `app.secret_key` (env var with dev fallback from Step 2) — do not add a second key mechanism
- Do not implement `/profile` content or expenses routes — placeholders stay as they are (except the guard on `/profile`)
- Do not touch `/register`, `/terms`, or unrelated templates/styles

## Definition of done

- [ ] `GET /login` renders the form with HTTP 200
- [ ] Submitting the seeded demo credentials (`demo@spendly.com` / `demo123`) redirects to `/profile` and the placeholder text appears
- [ ] Submitting a wrong password, or an unknown email, re-renders the login page with "Invalid email or password." and HTTP 400, with the email field repopulated and the password field empty
- [ ] Submitting the demo email with different letter case (`DEMO@spendly.com`) still logs in
- [ ] After logging in, the navbar shows "Sign out" instead of "Sign in" / "Get started"
- [ ] `GET /logout` while logged in redirects to the landing page, the navbar shows guest links again, and `GET /profile` afterwards redirects to `/login`
- [ ] `GET /profile` when not logged in redirects to `/login` (never shows the placeholder)
- [ ] A user registered in Step 2 can log in immediately with the credentials they registered
- [ ] `pytest` passes, including the new `tests/test_login.py`
