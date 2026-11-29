# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project overview

Spendly is a personal expense tracker intentended as a teaching project — a Flask app whose features are built incrementally, step by step. Some routes are implemented; others return placeholders ("coming in Step N") and are meant to be filled in.

## Tech stack

- Python 3 + Flask 3.1.3 (server-rendered Jinja2 templates)
- SQLite (planned; `database/db.py` is a stub)
- pytest + pytest-flask for testing
- Plain CSS and vanilla JS — no frameworks or bundlers

## Folder structure

```
app.py              Flask app and all routes
requirements.txt
database/
  __init__.py
  db.py             DB helper stub — implement get_db(), init_db(), seed_db()
templates/
  base.html         Shared layout: navbar + footer, extends blocks `title`, `head`, `content`
  landing.html, login.html, register.html, terms.html
static/
  css/style.css     Single global stylesheet (all pages)
  js/main.js        Global JS (currently empty placeholder)
```

## Application architecture

- All routes live in `app.py`; no blueprints, no app factory. `app` is a module-level `Flask` instance.
- Pages extend `base.html` and fill `{% block title %}` and `{% block content %}`.
- Routes split into: implemented pages (`/`, `/register`, `/login`, `/terms`) and placeholders returning strings (`/logout`, `/profile`, `/expenses/add`, `/expenses/<int:id>/edit`, `/expenses/<int:id>/delete`).
- `login.html` and `register.html` contain forms POSTing to `/login` and `/register`, but those routes are currently GET-only — authentication is not implemented yet.
- `base.html` links "Privacy Policy" to `#` (placeholder).

## Database structure

Not yet implemented. `database/db.py` is a comment-only stub specifying the intended interface:
- `get_db()` — SQLite connection with `row_factory` and foreign keys enabled
- `init_db()` — create tables with `CREATE TABLE IF NOT EXISTS`
- `seed_db()` — sample data for development

## Running the application

```bash
pip install -r requirements.txt
python app.py        # dev server at http://127.0.0.1:5000 (debug mode)
```

`app.py` binds `127.0.0.1` deliberately: macOS AirPlay Receiver occupies `*:5000`, and the IPv4 loopback binding lets both coexist.

## Development commands

```bash
pytest               # run the test suite
python -c "import app"  # quick syntax/import check
```

There is no linter, formatter, or build step configured.

## Coding conventions

- Route handlers use lowercase snake_case function names matching the page; templates referenced via `render_template`.
- Template names are lowercase (`landing.html`, not `Landing.html`).
- Styles are centralized in `static/css/style.css` — add new selectors there rather than inline styles.
- Client-side JS goes in `static/js/main.js`, vanilla only.
- Features are scoped tightly per step; avoid touching unrelated routes, templates, or styles when implementing a task.
