import os
import sqlite3
from functools import wraps

from flask import Flask, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from database.db import get_db, init_db, seed_db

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
# Profile page sample data (Step 4)                                   #
#                                                                     #
# Deliberately hardcoded: this step only designs the page. Step 5     #
# replaces these constants with queries against the ``expenses``      #
# table, using ``session["user_id"]``.                                #
# ------------------------------------------------------------------ #

PROFILE_USER = {
    "initials": "DU",
    "name": "Demo User",
    "email": "demo@spendly.com",
    "member_since": "January 15, 2026",
}

PROFILE_STATS = (
    {"label": "Total spent", "value": "$356.24"},
    {"label": "Transactions", "value": "8"},
    {"label": "Most frequent", "value": "Food"},
)

# Mirrors the eight rows inserted by ``seed_db()``, newest first.
PROFILE_TRANSACTIONS = (
    {"date": "Nov 18, 2026", "description": "Gift for a friend", "category": "Other", "amount": 40.00},
    {"date": "Nov 15, 2026", "description": "Coffee beans", "category": "Food", "amount": 12.99},
    {"date": "Nov 12, 2026", "description": "Household supplies", "category": "Shopping", "amount": 65.75},
    {"date": "Nov 10, 2026", "description": "Cinema ticket", "category": "Entertainment", "amount": 18.00},
    {"date": "Nov 08, 2026", "description": "Pharmacy", "category": "Health", "amount": 30.00},
    {"date": "Nov 06, 2026", "description": "Internet bill", "category": "Bills", "amount": 120.00},
    {"date": "Nov 04, 2026", "description": "Metro card top-up", "category": "Transport", "amount": 45.00},
    {"date": "Nov 02, 2026", "description": "Lunch at a cafe", "category": "Food", "amount": 24.50},
)

# Percentages are shares of the $356.24 total, pre-rounded for display.
PROFILE_CATEGORIES = (
    {"name": "Bills", "amount": 120.00, "percent": 33.7},
    {"name": "Shopping", "amount": 65.75, "percent": 18.5},
    {"name": "Transport", "amount": 45.00, "percent": 12.6},
    {"name": "Other", "amount": 40.00, "percent": 11.2},
    {"name": "Food", "amount": 37.49, "percent": 10.5},
    {"name": "Health", "amount": 30.00, "percent": 8.4},
    {"name": "Entertainment", "amount": 18.00, "percent": 5.1},
)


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
    return render_template(
        "profile.html",
        user=PROFILE_USER,
        stats=PROFILE_STATS,
        transactions=PROFILE_TRANSACTIONS,
        categories=PROFILE_CATEGORIES,
    )


@app.route("/expenses/add")
def add_expense():
    return "Add expense — coming in Step 7"


@app.route("/expenses/<int:id>/edit")
def edit_expense(id):
    return "Edit expense — coming in Step 8"


@app.route("/expenses/<int:id>/delete")
def delete_expense(id):
    return "Delete expense — coming in Step 9"


if __name__ == "__main__":
    # Port 5000 is shared with the macOS AirPlay Receiver, which binds *:5000
    # but not the IPv4 loopback — binding 127.0.0.1 lets both coexist.
    app.run(debug=True, host="127.0.0.1", port=5000)
