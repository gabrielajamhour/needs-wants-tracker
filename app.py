import io
import os
import sqlite3
from datetime import date, datetime, timedelta
from urllib.parse import urlsplit

from flask import (
    Flask,
    abort,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    session,
    url_for,
)
from flask_wtf.csrf import CSRFError, CSRFProtect
from werkzeug.security import check_password_hash

# Imports from other files in the project
from budget import build_cards, build_income_bar
from db import DEFAULT_DB_PATH, close_db, get_db
from helpers import (
    DEFAULT_EMOJI,
    cents_to_eur,
    cents_to_field,
    emoji_error,
    eur_to_cents,
    format_date,
    month_label,
    parse_month,
    shift_month,
)

app = Flask(__name__)
app.config["DATABASE"] = os.environ.get("TRACKER_DB", DEFAULT_DB_PATH)

# The secret key signs the session cookie. It must stay the same between restarts,
# or every device is locked again (locally it comes from .env, online from the WSGI file)
secret_key = os.environ.get("SECRET_KEY")
if not secret_key:
    raise RuntimeError("SECRET_KEY is not set. Add it to .env (see README: Run it locally).")
app.secret_key = secret_key

# Production turns on the settings that only work over HTTPS
app.config["PRODUCTION"] = os.environ.get("APP_ENV") == "production"

app.config.update(
    SESSION_COOKIE_SAMESITE="Lax",  # Other sites cannot send the cookie with their forms
    SESSION_COOKIE_SECURE=app.config["PRODUCTION"],  # HTTPS only (flask run uses HTTP)
    PERMANENT_SESSION_LIFETIME=timedelta(days=30),  # How long a device stays unlocked
)

app.config["WTF_CSRF_TIME_LIMIT"] = None
csrf = CSRFProtect(app)  # Every POST request must carry the session's token

# Access gate: one password for the whole app (login with users comes in v3)
app.config["PASSWORD_HASH"] = os.environ.get("APP_PASSWORD_HASH")
app.config["REQUIRE_PASSWORD"] = True

app.teardown_appcontext(close_db)  # Close connection when context finishes
app.add_template_filter(cents_to_eur, "eur")  # Simplify function usage
app.add_template_filter(month_label, "month_label")
app.add_template_filter(format_date, "date_label")

# Pages a visitor can open before entering the password
OPEN_ENDPOINTS = {"unlock", "static"}

# Types of expenses
TYPE_ORDER = ("needs", "wants", "savings")
VALID_TYPES = set(TYPE_ORDER)

# Custom order for category types
TYPE_ORDER_SQL = "CASE c.type WHEN 'needs' THEN 1 WHEN 'wants' THEN 2 ELSE 3 END"

MAX_AMOUNT_CENTS = 1_000_000_000  # 10,000,000.00 €
MAX_CATEGORY_NAME_LENGTH = 40
MAX_NAME_LENGTH = 100

# Helpers


def today():
    """Today's date; a function so tests can freeze it."""
    return date.today()


def remembered_month():
    """Return the month the user chose last, or the current month if none yet."""
    return session.get("month") or today().strftime("%Y-%m")


def get_categories(include_archived=False, keep_id=None):
    """Retrieve active categories, optionally including archived categories."""

    sql = "SELECT id, name, type, emoji, is_active FROM categories"

    params = []

    if not include_archived:
        # Active categories only, plus keep_id even if archived, so editing an expense
        # can still show its current category; -1 matches no category when there is none to keep
        sql += " WHERE is_active = 1 OR id = ?"
        params.append(keep_id if keep_id is not None else -1)

    sql += f""" ORDER BY is_active DESC, 
                {TYPE_ORDER_SQL.replace("c.type", "type")}, 
                name COLLATE NOCASE"""

    return get_db().execute(sql, params).fetchall()


def parse_expense_form(form, valid_category_ids):
    """Validate expense form data and return the parsed values and the errors by field."""
    name = form.get("name", "").strip()
    amount_cents = eur_to_cents(form.get("amount", ""))
    category_id = form.get("category_id", type=int)
    date_text = form.get("date", "")

    # One message per field, in the order the fields appear on the page
    errors = {}

    if amount_cents is None or amount_cents <= 0:
        errors["amount"] = (
            "Enter an amount greater than zero, using a comma for cents (e.g. 12,50)."
        )
    elif amount_cents > MAX_AMOUNT_CENTS:
        errors["amount"] = "Amount is too large."

    if not name:  # In Python, an empty string "" is considered false
        errors["name"] = "Enter a name."
    elif len(name) > MAX_NAME_LENGTH:
        errors["name"] = f"Name must be at most {MAX_NAME_LENGTH} characters."

    if category_id not in valid_category_ids:
        errors["category_id"] = "Choose a category."

    date_iso = None
    try:
        date_iso = datetime.strptime(date_text, "%Y-%m-%d").date().isoformat()
    except ValueError:
        errors["date"] = "Enter a valid date."

    return (name, amount_cents, date_iso, category_id), errors


def like_pattern(text):
    """Escape SQL LIKE wildcards and build a partial-match pattern."""
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def normalize_category_name(raw):
    """Normalize a category name by trimming and collapsing whitespace."""
    return " ".join(raw.lower().split())


def back_to_categories():
    """Redirect to the categories page while preserving a valid type filter."""
    show = request.form.get("show", "")

    return redirect(url_for("manage_categories", show=show if show in VALID_TYPES else None))


def safe_next(target):
    """Validate a redirect target and prevent external redirects."""

    default = url_for("list_expenses")

    if not target:  # url
        return default

    # Split the URL into components
    parts = urlsplit(target)

    if parts.scheme or parts.netloc or parts.path != default:
        # scheme: HTTP protocol (https or http);
        # netloc: domain (e.g.: google.com);
        # path: site path (e.g.: /expenses)
        # parts.netloc rejects URLs that specify a domain, and parts.scheme that specify a protocol
        return default

    return target


# Pages where "New expense" can be opened from, so "Back" and "Cancel" can return there
ORIGIN_PAGES = {"/", "/expenses", "/categories"}


def safe_origin(target):
    """Validate the page "New expense" was opened from; anything else goes back to Expenses."""

    default = url_for("list_expenses")

    if not target:
        return default

    parts = urlsplit(target)

    if parts.scheme or parts.netloc or parts.path not in ORIGIN_PAGES:
        return default

    return target


def safe_local_path(target, default):
    """Accept only a path on this site, so a link cannot send the user to another site."""

    # "//site.com" and "/\site.com" look like paths but browsers open them as other sites
    if not target or not target.startswith("/") or target.startswith("//") or "\\" in target:
        return default

    parts = urlsplit(target)
    if parts.scheme or parts.netloc:
        return default

    return target


def category_name_exists(db, name, exclude_id=None):
    """Check whether another category uses this name (case-insensitive)."""
    row = db.execute(
        "SELECT 1 FROM categories WHERE name = ? COLLATE NOCASE AND id != ?",
        (name, exclude_id or -1),
    ).fetchone()
    return row is not None


def count_categories_by_type():
    """Count the categories of each type, archived ones included; the key "" is the total."""
    counts = {"needs": 0, "wants": 0, "savings": 0}
    rows = get_db().execute("SELECT type, COUNT(*) AS n FROM categories GROUP BY type")
    for row in rows:
        counts[row["type"]] = row["n"]
    counts[""] = sum(counts.values())
    return counts


def render_categories(show, form=None, edit=None, errors=None, status=200):
    """Render the categories page, optionally with what the user typed after an error."""
    where, params = ("WHERE c.type = ?", (show,)) if show else ("", ())
    rows = (
        get_db()
        .execute(
            f"""
        SELECT c.id, c.name, c.emoji, c.type, c.is_active, COUNT(e.id) AS uses
        FROM categories c
            LEFT JOIN expenses e ON e.category_id = c.id
        {where}
        GROUP BY c.id
        ORDER BY {TYPE_ORDER_SQL}, c.is_active DESC, c.name COLLATE NOCASE
        """,
            params,
        )
        .fetchall()
    )

    # One group per type, in the usual order; types with nothing to show are left out
    groups = [
        {"type": kind, "categories": [c for c in rows if c["type"] == kind]} for kind in TYPE_ORDER
    ]
    groups = [group for group in groups if group["categories"]]

    # "Rename" links open the page with ?edit=<id>: that row becomes the rename form
    if edit is None:
        edit_id = request.args.get("edit", type=int)
        current = next((c for c in rows if c["id"] == edit_id), None)
        if current:
            edit = {
                "id": current["id"],
                "name": current["name"].capitalize(),
                "emoji": current["emoji"],
            }

    form = form or {"name": "", "type": "", "emoji": DEFAULT_EMOJI}

    return (
        render_template(
            "categories.html",
            groups=groups,
            selected=show,
            form=form,
            edit=edit,
            errors=errors or {},
            counts=count_categories_by_type(),
        ),
        status,
    )


@app.context_processor
def inject_constants():
    """Make application constants available to all templates."""
    return {
        "MAX_CATEGORY_NAME_LENGTH": MAX_CATEGORY_NAME_LENGTH,
        "MAX_NAME_LENGTH": MAX_NAME_LENGTH,
        "TYPE_ORDER": TYPE_ORDER,
    }


@app.before_request
def require_unlock():
    """Send a visitor who has not entered the password to the unlock page."""
    if not app.config["REQUIRE_PASSWORD"] or request.endpoint in OPEN_ENDPOINTS:
        return None

    if session.get("unlocked"):
        return None

    return redirect(url_for("unlock", next=request.full_path.rstrip("?")))


@app.route("/expenses")
def list_expenses():
    """Display expenses with the selected filters and totals."""
    db = get_db()

    month = request.args.get("month")
    category_id = request.args.get("category_id", type=int)
    category_type = request.args.get("type", "")
    search_query = request.args.get("q", "").strip()

    conditions, params = [], []

    if month is None:
        month = remembered_month()
    elif month in ("", "all"):
        month = ""
    else:
        month = parse_month(month) or remembered_month()  # A bad value in the URL is ignored

    if month:
        session["month"] = month  # Shared with the other pages
        conditions.append("strftime('%Y-%m', e.date) = ?")
        params.append(month)

    if category_id:
        conditions.append("e.category_id = ?")
        params.append(category_id)

    if category_type in VALID_TYPES:
        conditions.append("c.type = ?")
        params.append(category_type)
    else:
        category_type = ""

    if search_query:
        conditions.append("e.name LIKE ? ESCAPE '\\'")
        params.append(like_pattern(search_query))

    # Filters that travel with the month links
    keep = {
        key: value
        for key, value in (
            ("category_id", category_id),
            ("type", category_type),
            ("q", search_query),
        )
        if value
    }

    month_links = None

    if month:
        month_links = {
            "month": month,
            "prev_url": url_for("list_expenses", month=shift_month(month, -1), **keep),
            "next_url": url_for("list_expenses", month=shift_month(month, 1), **keep),
            "keep": keep,
        }

    where = "WHERE " + " AND ".join(conditions) if conditions else ""

    expenses = db.execute(
        f""" 
        SELECT e.id, e.date, e.name, e.amount_cents,
               c.name AS category, c.emoji AS emoji, c.type
        FROM expenses e
            JOIN categories c ON c.id = e.category_id
        {where}
        ORDER BY e.date DESC, e.id DESC
        """,
        params,
    ).fetchall()
    # 'f' allows you to insert the 'where' variable into the query

    return render_template(
        "expenses.html",
        expenses=expenses,
        total=sum(e["amount_cents"] for e in expenses),
        categories=get_categories(include_archived=True),
        filters={
            "month": month,
            "category_id": category_id,
            "type": category_type,
            "q": search_query,
        },
        month_links=month_links,
        all_months_url=url_for("list_expenses", month="all", **keep),
        one_month_url=url_for("list_expenses", **keep),
    )


@app.route("/expenses/new", methods=["GET", "POST"])
def new_expense():
    """Display the expense form or create a new expense."""

    categories = get_categories()

    origin = request.args.get("next")  # The page the person came from, if any
    back_url = safe_origin(origin)

    if request.method == "POST":
        values, errors = parse_expense_form(request.form, {c["id"] for c in categories})

        if not errors:  # In Python, an empty dict is considered false
            db = get_db()
            db.execute(
                "INSERT INTO expenses (name, amount_cents, date, category_id) VALUES (?, ?, ?, ?)",
                values,
            )  # No need for .fetchall() since INSERT does not return records
            db.commit()

            flash("Expense added.", "success")  # Flask's temporary messaging system

            if request.form.get("action") == "add_another":
                return redirect(url_for("new_expense", next=origin))

            return redirect(url_for("list_expenses", month=values[2][:7]))

        return render_template(
            "expense_form.html",
            heading="New expense",
            categories=categories,
            form=request.form,
            errors=errors,
            back_url=back_url,
            add_another=True,
        ), 400

    return render_template(
        "expense_form.html",
        heading="New expense",
        categories=categories,
        form={"date": today().isoformat()},
        back_url=back_url,
        use_draft=True,
        add_another=True,
    )


@app.route("/expenses/<int:expense_id>/edit", methods=["GET", "POST"])
def edit_expense(expense_id):
    """Display the expense form or update an existing expense."""

    db = get_db()
    expense = db.execute(
        "SELECT id, name, amount_cents, date, category_id FROM expenses WHERE id = ?",
        (expense_id,),
    ).fetchone()

    if expense is None:
        abort(404)
        # Helper function used in web frameworks to halt the execution
        # and return an HTTP 404 (Not Found) error

    back_url = safe_next(request.args.get("next"))

    categories = get_categories(keep_id=expense["category_id"])

    if request.method == "POST":
        values, errors = parse_expense_form(request.form, {c["id"] for c in categories})

        if not errors:
            db.execute(
                "UPDATE expenses SET name = ?, amount_cents = ?, date = ?, "
                "category_id = ? WHERE id = ?",
                (*values, expense_id),
            )
            db.commit()

            flash("Expense updated.", "success")

            return redirect(back_url)

        return render_template(
            "expense_form.html",
            heading="Edit expense",
            categories=categories,
            form=request.form,
            errors=errors,
            back_url=back_url,
        ), 400

    form = {
        "name": expense["name"],
        "amount": cents_to_field(expense["amount_cents"]),
        "date": expense["date"],
        "category_id": expense["category_id"],
    }

    return render_template(
        "expense_form.html",
        heading="Edit expense",
        categories=categories,
        form=form,
        back_url=back_url,
    )


@app.post("/expenses/<int:expense_id>/delete")
def delete_expense(expense_id):
    """Delete an expense and redirect to the previous page."""

    db = get_db()
    cursor = db.execute("DELETE FROM expenses WHERE id = ?", (expense_id,))
    db.commit()

    if cursor.rowcount == 0:
        abort(404)

    flash("Expense deleted.", "success")

    return redirect(safe_next(request.args.get("next")))


@app.route("/", methods=["GET", "POST"])
def summary():
    """Display the monthly spending summary and manage income."""

    db = get_db()

    # The user can choose which month they wish to view
    # If none is selected, it shows the month chosen last (or the current month)
    requested = request.values.get("month")
    month = parse_month(requested) if requested else None

    if requested and month is None and request.method == "POST":
        abort(400)

    month = month or remembered_month()  # A bad value in a link is ignored
    session["month"] = month

    # The income form is hidden until the user asks to edit (link with ?edit=income)
    editing = request.args.get("edit") == "income"

    # What the income form shows again when the submitted value is not valid
    income_error = None
    submitted_income = None
    status = 200

    if request.method == "POST":
        raw_income = request.form.get("income", "")
        income_cents = eur_to_cents(raw_income)

        if income_cents is None or not 0 <= income_cents <= MAX_AMOUNT_CENTS:
            # Show the page again with the form open, what the user typed and the message
            income_error = "Enter a valid income (e.g. 1.000,00)."
            submitted_income = raw_income
            editing = True
            status = 400

        else:
            db.execute(
                "INSERT INTO budgets (month, income_cents) VALUES (?, ?) "
                "ON CONFLICT(month) DO UPDATE "
                "SET income_cents = excluded.income_cents",
                (month, income_cents),
            )
            # 'excluded' is a special SQLite reference to the value that
            # was attempted to be inserted but could not be, due to a conflict

            db.commit()

            flash("Income saved.", "success")

            return redirect(url_for("summary", month=month))

    budget = db.execute(
        "SELECT income_cents FROM budgets WHERE month = ?",
        (month,),  # single-value tuple
    ).fetchone()

    income = budget["income_cents"] if budget else None

    # A month without income starts from the latest earlier month that has one
    income_value = cents_to_field(income) if income is not None else ""
    suggested_from = None

    if editing and income is None:
        previous = db.execute(
            "SELECT month, income_cents FROM budgets WHERE month < ? ORDER BY month DESC LIMIT 1",
            (month,),
        ).fetchone()

        if previous:
            income_value = cents_to_field(previous["income_cents"])
            suggested_from = previous["month"]

    # After an invalid value the field shows what the user typed, not the suggestion
    if submitted_income is not None:
        income_value = submitted_income
        suggested_from = None

    category_totals = db.execute(
        """
        SELECT c.name, c.emoji, c.type, COALESCE(SUM(e.amount_cents), 0) AS total
        FROM categories c
        LEFT JOIN expenses e 
               ON e.category_id = c.id AND strftime('%Y-%m', e.date) = ?
        GROUP BY c.id
        ORDER BY c.type, total DESC, c.name COLLATE NOCASE
        """,
        (month,),
    ).fetchall()
    # Use LEFT JOIN to also get categories without expenses
    # Use COALESCE to substitute NULL values to 0,
    # as a category with no expenses returns NULL when attempting to do the SUM

    # Store the total spent by category type (needs, wants and savings)
    spent = {}

    for row in category_totals:
        spent[row["type"]] = spent.get(row["type"], 0) + row["total"]

    total_spent = sum(spent.values())

    # Budget cards
    cards = build_cards(income, spent)

    income_bar = build_income_bar(income, spent)
    left = income - total_spent if income is not None else None

    month_links = {
        "month": month,
        "prev_url": url_for("summary", month=shift_month(month, -1)),
        "next_url": url_for("summary", month=shift_month(month, 1)),
    }

    return render_template(
        "summary.html",
        month=month,
        income=income,
        editing=editing,
        income_value=income_value,
        income_error=income_error,
        suggested_from=suggested_from,
        cards=cards,
        income_bar=income_bar,
        left=left,
        total_spent=total_spent,
        breakdown=[r for r in category_totals if r["total"] > 0],
        # So as to not display categories with zero spending
        month_links=month_links,
    ), status


@app.get("/summary")
def summary_legacy():
    """Old URL of the summary; it moved to the home page."""
    return redirect(url_for("summary", **request.args.to_dict()), code=301)


@app.get("/suggest-category")
def suggest_category():
    """Return the category most often used with this expense name, as JSON."""

    name = request.args.get("name", "").strip()

    if not name:
        return jsonify(suggestion=None)

    category_row = (
        get_db()
        .execute(
            """
        SELECT c.id, c.name, c.emoji, c.type
        FROM expenses e
            JOIN categories c ON c.id = e.category_id
        WHERE lower(e.name) = lower(?) AND c.is_active = 1
        GROUP BY c.id
        ORDER BY COUNT(*) DESC, MAX(e.date) DESC
        LIMIT 1
        """,
            (name,),
        )
        .fetchone()
    )
    # ORDER BY COUNT(*) causes the most frequently used category to appear as a suggestion
    # If two categories have the exact same number of occurrences,
    # they are sorted by the most recent date (MAX(e.date))
    # LIMIT 1 ensures that only one suggestion is returned

    if category_row is None:
        return jsonify(suggestion=None)

    return jsonify(
        suggestion={
            "id": category_row["id"],
            "name": category_row["name"].capitalize(),
            "emoji": category_row["emoji"],
            "type": category_row["type"],
        }
    )


@app.route("/categories", methods=["GET", "POST"])
def manage_categories():
    """Display categories or create a new category."""
    db = get_db()
    show = request.values.get("show", "")
    if show not in VALID_TYPES:
        show = ""

    if request.method == "POST":
        raw_name = request.form.get("name", "")
        name = normalize_category_name(raw_name)
        category_type = request.form.get("type", "")
        emoji = request.form.get("emoji", "").strip() or DEFAULT_EMOJI
        emoji_problem = emoji_error(emoji)

        # One message per field, in the order the fields appear on the page
        errors = {}

        if emoji_problem:
            errors["emoji"] = emoji_problem

        if not name:
            errors["name"] = "Enter a category name."
        elif len(name) > MAX_CATEGORY_NAME_LENGTH:
            errors["name"] = f"Category name must be at most {MAX_CATEGORY_NAME_LENGTH} characters."
        elif category_name_exists(db, name):
            errors["name"] = "That category already exists."

        if category_type not in VALID_TYPES:
            errors["type"] = "Choose a type."

        if errors:
            return render_categories(
                show,
                form={"name": raw_name, "type": category_type, "emoji": emoji},
                errors=errors,
                status=400,
            )

        db.execute(
            "INSERT INTO categories (name, type, emoji) VALUES (?, ?, ?)",
            (name, category_type, emoji),
        )
        db.commit()
        flash("Category added.", "success")
        return redirect(url_for("manage_categories", show=category_type))  # show where it landed

    return render_categories(show)


@app.post("/categories/<int:category_id>/edit")
def edit_category(category_id):
    """Change a category's name and/or emoji."""

    db = get_db()

    category = db.execute(
        "SELECT name, emoji FROM categories WHERE id = ?", (category_id,)
    ).fetchone()

    if category is None:
        abort(404)

    show = request.form.get("show", "")
    if show not in VALID_TYPES:
        show = ""

    raw_name = request.form.get("name", "")
    name = normalize_category_name(raw_name)
    emoji = request.form.get("emoji", "").strip() or category["emoji"]
    emoji_problem = None if emoji == category["emoji"] else emoji_error(emoji)

    # One message per field, in the order the fields appear in the row
    errors = {}

    if emoji_problem:
        errors["emoji"] = emoji_problem

    if not name or len(name) > MAX_CATEGORY_NAME_LENGTH:
        errors["name"] = f"Enter a name of up to {MAX_CATEGORY_NAME_LENGTH} characters."
    elif name != category["name"] and category_name_exists(db, name, category_id):
        errors["name"] = "That category already exists."

    if errors:
        edit = {"id": category_id, "name": raw_name, "emoji": emoji, "errors": errors}
        return render_categories(show, edit=edit, status=400)

    if name == category["name"] and emoji == category["emoji"]:
        flash("No changes to save.", "info")
    else:
        db.execute(
            "UPDATE categories SET name = ?, emoji = ? WHERE id = ?",
            (name, emoji, category_id),
        )
        db.commit()

        flash("Category updated.", "success")

    return back_to_categories()


@app.post("/categories/<int:category_id>/toggle")
def toggle_category(category_id):
    """Activate or archive a category."""

    db = get_db()

    cursor = db.execute(
        "UPDATE categories SET is_active = 1 - is_active WHERE id = ?", (category_id,)
    )
    db.commit()

    if cursor.rowcount == 0:
        abort(404)

    flash("Category updated.", "success")

    return back_to_categories()


@app.get("/backup")
def download_backup():
    """Send a consistent copy of the whole database, named with today's date."""

    # The backup API copies the database page by page, so the copy is consistent
    # even if a write happens at the same time (copying the file directly is not)
    copy = sqlite3.connect(":memory:")
    try:
        get_db().backup(copy)
        data = copy.serialize()  # The in-memory copy as the bytes of a .db file
    finally:
        copy.close()

    response = send_file(
        io.BytesIO(data),
        mimetype="application/vnd.sqlite3",
        as_attachment=True,
        download_name=f"tracker-{today().isoformat()}.db",
    )
    response.headers["Cache-Control"] = "no-store"  # Financial data: never keep it in a cache
    return response


@app.route("/unlock", methods=["GET", "POST"])
def unlock():
    """Ask for the app's password and remember on this device that it was entered."""

    target = safe_local_path(request.values.get("next"), url_for("summary"))

    if session.get("unlocked"):
        return redirect(target)

    password_hash = app.config["PASSWORD_HASH"]
    error = None if password_hash else "Access is not set up yet (APP_PASSWORD_HASH is missing)."
    status = 200

    if request.method == "POST" and password_hash:
        try:
            password_ok = check_password_hash(password_hash, request.form.get("password", ""))
        except ValueError:  # The hash in APP_PASSWORD_HASH is malformed (e.g. copied in part)
            password_ok = False
            error = "Access is not set up correctly (APP_PASSWORD_HASH is not a valid hash)."
        else:
            error = None if password_ok else "Wrong password."

        if password_ok:
            session.clear()  # Start a fresh session once the password is right
            session["unlocked"] = True
            session.permanent = True  # Stay unlocked after the browser closes (30 days)
            return redirect(target)

        status = 400

    elif request.method == "POST":
        status = 400

    return render_template("unlock.html", error=error, next=target), status


@app.post("/lock")
def lock():
    """Forget on this device that the password was entered."""
    session.clear()
    return redirect(url_for("unlock"))


@app.after_request
def set_security_headers(response):
    """Add security-related HTTP headers to every response."""
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    # prevents the browser from “guessing” a content type different from the one declared
    response.headers.setdefault("X-Frame-Options", "DENY")
    # prevents another site from placing your app and trick the user into clicking
    response.headers.setdefault("Referrer-Policy", "same-origin")
    # only sends the source address when navigating within the site itself

    if app.config["PRODUCTION"]:
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
        # tells the browser to open this site only over HTTPS for the next year

    return response


@app.errorhandler(CSRFError)
def handle_csrf_error(error):
    """Send the user back to the form with a message instead of a bare 400 page."""
    flash("This form expired. Please try again.", "error")

    # Go back only to a page of this site; anything else goes to the Summary
    referrer = urlsplit(request.referrer or "")
    if referrer.netloc == request.host and referrer.path:
        query = f"?{referrer.query}" if referrer.query else ""
        return redirect(referrer.path + query)

    return redirect(url_for("summary"))
