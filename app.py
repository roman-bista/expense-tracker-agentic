import calendar
import os
import sqlite3
from datetime import date, datetime
from functools import wraps

from flask import (
    Flask,
    abort,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from database.db import CATEGORIES, get_db, init_db, seed_db

app = Flask(__name__)

# Needed for flash(). Use a real value in production (export SECRET_KEY=...).
app.secret_key = os.environ.get("SECRET_KEY", "dev")

# Prepare the data layer before any route can be hit.
with app.app_context():
    init_db()
    seed_db()


def _validate_registration(name, email, password):
    """Return an error message for invalid registration input, else None.

    Expects ``name`` and ``email`` to be normalised already (stripped, email
    lowercased) so whitespace-only values are rejected here.
    """
    if not name:
        return "Please enter your name."

    at = email.find("@")
    if at == -1 or "." not in email[at + 1:]:
        return "Please enter a valid email address."

    if len(password) < 8:
        return "Password must be at least 8 characters."

    return None


def _validate_expense(amount_text, category, date_text):
    """Return an error message for invalid expense input, else None."""
    try:
        amount = float(amount_text)
    except (TypeError, ValueError):
        return "Please enter a valid amount."
    if amount <= 0:
        return "Please enter a valid amount."

    if category not in CATEGORIES:
        return "Please choose a valid category."

    try:
        datetime.strptime(date_text, "%Y-%m-%d")
    except (TypeError, ValueError):
        return "Please enter a valid date."

    return None


def _login_required(view):
    """Redirect to the sign-in page when no user is in the session."""

    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            flash("Please sign in to continue.")
            return redirect(url_for("login"))
        return view(*args, **kwargs)

    return wrapped


# ------------------------------------------------------------------ #
# Profile data helpers (Step 5)                                       #
#                                                                     #
# Step 4 hardcoded the page content; these functions replace those    #
# constants with queries scoped to the signed-in user's ``user_id``.  #
# Each takes an open connection so the view can reuse one transaction. #
# ------------------------------------------------------------------ #

# Recent transactions shown on the profile page.
RECENT_TX_LIMIT = 10

# Date-filter choices for the profile page, in display order (Step 6).
PERIODS = (
    {"value": "all", "label": "All time"},
    {"value": "month", "label": "This month"},
    {"value": "last_month", "label": "Last month"},
    {"value": "quarter", "label": "Last 3 months"},
)


def _iso(value):
    """Format a ``date`` as the YYYY-MM-DD text stored in ``expenses.date``."""
    return f"{value:%Y-%m-%d}"


def _months_back(day, months):
    """Return the first day of the month ``months`` before ``day``'s month."""
    index = (day.month - 1) - months
    year, month = divmod(index, 12)
    return date(day.year + year, month + 1, 1)


def _period_bounds(period):
    """Return the inclusive ``(start, end)`` date window for a period.

    Values are ``YYYY-MM-DD`` strings comparable with ``expenses.date``;
    ``None`` means unbounded. Unknown periods fall back to "all time".
    Uses :func:`datetime.date.today` so tests can monkeypatch ``app.date``.
    """
    today = date.today()

    if period == "month":
        return _iso(today.replace(day=1)), None

    if period == "last_month":
        first_of_prev = _months_back(today, 1)
        last_day = calendar.monthrange(first_of_prev.year, first_of_prev.month)[1]
        return _iso(first_of_prev), _iso(first_of_prev.replace(day=last_day))

    if period == "quarter":
        return _iso(_months_back(today, 3)), None

    return None, None  # "all" and anything unrecognised


def _period_options(active):
    """Return ``PERIODS`` with an ``active`` flag for the template."""
    return [
        {**period, "active": period["value"] == active}
        for period in PERIODS
    ]


def _date_clause(bounds):
    """Return the SQL fragment and parameters for an optional date window.

    ``bounds`` is a ``(start, end)`` pair where either side may be ``None``;
    the fragment is appended to a ``WHERE user_id = ?`` clause.
    """
    if not bounds:
        return "", []
    clause, params = "", []
    start, end = bounds
    if start:
        clause += " AND date >= ?"
        params.append(start)
    if end:
        clause += " AND date <= ?"
        params.append(end)
    return clause, params


def _format_member_since(created_at):
    """Render a ``users.created_at`` value as "January 15, 2026"."""
    if not created_at:
        return "—"
    try:
        return datetime.strptime(created_at[:10], "%Y-%m-%d").strftime("%B %-d, %Y")
    except (TypeError, ValueError):
        return created_at


def _initials(name):
    """Up to two uppercase initials from a display name ("Demo User" -> "DU")."""
    words = (name or "").split()
    return "".join(word[0] for word in words[:2]).upper() or "?"


def _format_tx_date(value):
    """Render an ``expenses.date`` value (YYYY-MM-DD) as "Nov 18, 2026".

    Returns the value unchanged when it is empty or not a valid date.
    """
    if not value:
        return value
    try:
        return datetime.strptime(value, "%Y-%m-%d").strftime("%b %-d, %Y")
    except (TypeError, ValueError):
        return value


def _profile_transactions(conn, user_id, bounds=None):
    """Return the user's most recent expenses, newest first.

    At most ``RECENT_TX_LIMIT`` rows, optionally restricted to the
    ``bounds`` ``(start, end)`` window; each dict has ``date`` (formatted),
    ``description`` (empty string when NULL), ``category`` and ``amount``.
    """
    date_sql, date_params = _date_clause(bounds)
    rows = conn.execute(
        "SELECT id, date, description, category, amount"
        " FROM expenses WHERE user_id = ?" + date_sql +
        " ORDER BY date DESC, id DESC LIMIT ?",
        (user_id, *date_params, RECENT_TX_LIMIT),
    ).fetchall()
    return [
        {
            "id": row["id"],
            "date": _format_tx_date(row["date"]),
            "description": row["description"] or "",
            "category": str(row["category"]),
            "amount": row["amount"],
        }
        for row in rows
    ]


def _profile_stats(conn, user_id, bounds=None):
    """Return the three summary tiles for the user's expenses.

    The "Top category" tile is the category with the highest total spend, not
    the most frequent one. A user with no expenses gets "$0.00", "0" and an
    em dash. ``bounds`` optionally restricts all tiles to a date window.
    """
    date_sql, date_params = _date_clause(bounds)

    totals = conn.execute(
        "SELECT COALESCE(SUM(amount), 0.0) AS total, COUNT(*) AS tx_count"
        " FROM expenses WHERE user_id = ?" + date_sql,
        (user_id, *date_params),
    ).fetchone()

    top = conn.execute(
        "SELECT category FROM expenses WHERE user_id = ?" + date_sql +
        " GROUP BY category ORDER BY SUM(amount) DESC LIMIT 1",
        (user_id, *date_params),
    ).fetchone()

    return [
        {"label": "Total spent", "value": f"${totals['total']:.2f}"},
        {"label": "Transactions", "value": str(totals["tx_count"])},
        {"label": "Top category", "value": top["category"] if top else "—"},
    ]


def _profile_categories(conn, user_id, bounds=None):
    """Return per-category totals with their share of overall spend.

    Each entry is ``{"name", "amount", "percent"}`` ordered by amount
    descending; an account with no expenses yields an empty list.
    ``bounds`` optionally restricts the breakdown to a date window.
    """
    date_sql, date_params = _date_clause(bounds)

    rows = conn.execute(
        "SELECT category, SUM(amount) AS cat_total FROM expenses"
        " WHERE user_id = ?" + date_sql + " GROUP BY category"
        " ORDER BY cat_total DESC",
        (user_id, *date_params),
    ).fetchall()

    grand_total = sum(row["cat_total"] for row in rows)
    if not grand_total:
        return []

    return [
        {
            "name": row["category"],
            "amount": row["cat_total"],
            "percent": round(row["cat_total"] / grand_total * 100, 1),
        }
        for row in rows
    ]


# ------------------------------------------------------------------ #
# Routes                                                              #
# ------------------------------------------------------------------ #

@app.route("/")
def landing():
    return render_template("landing.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET" and "user_id" in session:
        return redirect(url_for("profile"))

    if request.method == "GET":
        return render_template("register.html")

    # Normalise before validating so whitespace-only values fail.
    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    error = _validate_registration(name, email, password)
    if error:
        return render_template("register.html", error=error, name=name, email=email), 400

    conn = get_db()
    try:
        conn.execute(
            "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
            (name, email, generate_password_hash(password)),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        # The email UNIQUE constraint is the source of truth for duplicates.
        return render_template(
            "register.html",
            error="An account with that email already exists.",
            name=name,
            email=email,
        ), 400
    finally:
        conn.close()

    flash("Account created — please sign in.")
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET" and "user_id" in session:
        return redirect(url_for("profile"))

    if request.method == "GET":
        return render_template("login.html")

    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    # A missing account and a wrong password must look identical.
    error = "Invalid email or password."

    conn = get_db()
    try:
        user = conn.execute(
            "SELECT id, name, password_hash FROM users WHERE email = ?", (email,)
        ).fetchone()
    finally:
        conn.close()

    if user is None or not check_password_hash(user["password_hash"], password):
        return render_template("login.html", error=error, email=email), 400

    session.clear()
    session["user_id"] = user["id"]
    session["name"] = user["name"]
    return redirect(url_for("profile"))


@app.route("/terms")
def terms():
    return render_template("terms.html")


# ------------------------------------------------------------------ #
# Placeholder routes — students will implement these                  #
# ------------------------------------------------------------------ #

@app.route("/logout")
def logout():
    session.clear()
    flash("You have been signed out.")
    return redirect(url_for("landing"))


@app.route("/profile")
@_login_required
def profile():
    user_id = session["user_id"]

    # Unknown periods fall back to "all time" rather than erroring.
    period = request.args.get("period", "all")
    if period not in {choice["value"] for choice in PERIODS}:
        period = "all"
    bounds = _period_bounds(period)

    conn = get_db()
    try:
        row = conn.execute(
            "SELECT name, email, created_at FROM users WHERE id = ?", (user_id,)
        ).fetchone()

        user = {
            "initials": _initials(row["name"]),
            "name": row["name"],
            "email": row["email"],
            "member_since": _format_member_since(row["created_at"]),
        }
        transactions = _profile_transactions(conn, user_id, bounds)
        stats = _profile_stats(conn, user_id, bounds)
        categories = _profile_categories(conn, user_id, bounds)
    finally:
        conn.close()

    return render_template(
        "profile.html",
        user=user,
        stats=stats,
        transactions=transactions,
        categories=categories,
        period=period,
        periods=_period_options(period),
    )


def _expense_categories(selected=None):
    """Return ``CATEGORIES`` as option dicts flagging the chosen one."""
    return [
        {"name": category, "is_selected": category == selected}
        for category in CATEGORIES
    ]


@app.route("/expenses/add", methods=["GET", "POST"])
@_login_required
def add_expense():
    if request.method == "GET":
        return render_template(
            "add_expense.html", categories=_expense_categories()
        )

    amount_text = request.form.get("amount", "").strip()
    category = request.form.get("category", "").strip()
    date_text = request.form.get("date", "").strip()
    description = request.form.get("description", "").strip()

    error = _validate_expense(amount_text, category, date_text)
    if error:
        return render_template(
            "add_expense.html",
            error=error,
            amount=amount_text,
            category=category,
            date=date_text,
            description=description,
            categories=_expense_categories(category),
        ), 400

    conn = get_db()
    try:
        conn.execute(
            "INSERT INTO expenses (user_id, amount, category, date, description)"
            " VALUES (?, ?, ?, ?, ?)",
            (
                session["user_id"],
                float(amount_text),
                category,
                date_text,
                description or None,
            ),
        )
        conn.commit()
    finally:
        conn.close()

    flash("Expense added.")
    return redirect(url_for("profile"))


@app.route("/expenses/<int:id>/edit", methods=["GET", "POST"])
@_login_required
def edit_expense(id):
    conn = get_db()
    try:
        expense = conn.execute(
            "SELECT id, amount, category, date, description"
            " FROM expenses WHERE id = ? AND user_id = ?",
            (id, session["user_id"]),
        ).fetchone()
    finally:
        conn.close()

    # A missing id and someone else's id are indistinguishable on purpose.
    if expense is None:
        abort(404)

    if request.method == "GET":
        return render_template(
            "edit_expense.html",
            expense_id=expense["id"],
            amount=f"{expense['amount']:.2f}",
            category=expense["category"],
            date=expense["date"],
            description=expense["description"] or "",
            categories=_expense_categories(expense["category"]),
        )

    amount_text = request.form.get("amount", "").strip()
    category = request.form.get("category", "").strip()
    date_text = request.form.get("date", "").strip()
    description = request.form.get("description", "").strip()

    error = _validate_expense(amount_text, category, date_text)
    if error:
        return render_template(
            "edit_expense.html",
            error=error,
            expense_id=id,
            amount=amount_text,
            category=category,
            date=date_text,
            description=description,
            categories=_expense_categories(category),
        ), 400

    conn = get_db()
    try:
        conn.execute(
            "UPDATE expenses SET amount = ?, category = ?, date = ?, description = ?"
            " WHERE id = ? AND user_id = ?",
            (
                float(amount_text),
                category,
                date_text,
                description or None,
                id,
                session["user_id"],
            ),
        )
        conn.commit()
    finally:
        conn.close()

    flash("Expense updated.")
    return redirect(url_for("profile"))


@app.route("/expenses/<int:id>/delete")
def delete_expense(id):
    return "Delete expense — coming in Step 9"


if __name__ == "__main__":
    # Port 5000 is shared with the macOS AirPlay Receiver, which binds *:5000
    # but not the IPv4 loopback — binding 127.0.0.1 lets both coexist.
    app.run(debug=True, host="127.0.0.1", port=5000)
