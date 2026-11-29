# Needs/Wants Tracker

#### Video Demo: <PASTE THE VIDEO URL HERE>

#### Description:

A small web app to track personal spending against the 50/30/20 rule. Built with Flask, SQLite and Jinja as the final project for CS50.

I used to track my spending in Notion. It worked, but every month I had to link each expense to that month and to a month-specific category, and the totals were something I maintained by hand. Needs/Wants Tracker replaces that routine with a tool that does the bookkeeping itself, so registering an expense takes a few seconds and the answer to "how much can I still spend this month?" is always on the first screen.

The app splits a month's income into three buckets:

- **Needs** (50%) and **Wants** (30%) are *caps*. Going over one is flagged.
- **Savings** (20%) is a *goal*. Saving more than planned is never treated as a problem.

**Left to spend** is the month's income minus everything registered that month, savings included.

What the app does:

- **Summary** (`/`): the month's income, the Left to spend figure, a bar showing where the income went, and one column per bucket with its limit, what was spent and what is left, grouped by category. Income is set once per month, and a new month starts from the previous month's income.
- **Expenses** (`/expenses`): the month's expenses, with month arrows and a month picker, and filters by category, type and a text search. Editing or deleting an expense returns you to the same filtered list.
- **New expense**: name, amount, date and category. When the name has been used before, the app *suggests* the category you used most for it. It never applies it on its own: you confirm. "Save and add another" keeps you on the form.
- **Categories**: 19 default categories, plus your own with an emoji picker. Categories can be renamed and archived, never deleted.

The interface is in English and uses European formats: a decimal comma (`12,50`) and dates as `dd/mm/yyyy`.

## How to run

You need Python 3 (developed with Python 3.14.4). The commands below are for PowerShell on Windows; on macOS or Linux, activate the environment with `source .venv/bin/activate`.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python init_db.py
flask run
```

`init_db.py` creates `instance/tracker.db` with the default categories and no expenses. Then open http://127.0.0.1:5000.

To try the app with data, create a demo database with three months of sample expenses and point the app at it:

```powershell
python seed_demo.py
$env:TRACKER_DB = "$PWD\instance\demo.db"
flask run
```

`TRACKER_DB` chooses the database file, and `SECRET_KEY` (optional) fixes the session key; without it a random key is generated each time the app starts. The page loads two Google Fonts and the emoji picker from CDNs, so a connection helps the first time.

## Files

| File | What it does |
|---|---|
| `app.py` | The Flask routes and the rules around them: expenses, categories, the monthly summary, the category suggestion, form validation and the safe redirect (`next`). |
| `budget.py` | The 50/30/20 rules: limits per bucket, usage, over-the-cap status and the income bar. No Flask, so it is easy to test. |
| `db.py` | One SQLite connection per request, with foreign keys on. |
| `helpers.py` | Euros to cents and back (European format), dates and months, and emoji validation by Unicode grapheme. |
| `schema.sql`, `seed.sql` | The three tables (`categories`, `expenses`, `budgets`) with constraints and indexes, and the default categories. |
| `init_db.py`, `seed_demo.py` | Create the real database and the demo database. |
| `templates/` | `layout.html` (header, footer, flash messages), `summary.html`, `expenses.html`, `expense_form.html`, `categories.html`, and small partials for the month navigation and the warning icon. |
| `static/styles.css` | All the styles, built on the tokens in `DESIGN.md`. |
| `static/*.js` | Small enhancements, none of them required: category suggestion on the expense form, month picker, auto-applied filters, delete confirmation dialog, emoji picker, expense draft kept while you visit another page, flash messages that fade, and the show/hide toggle of the add-category form on narrow screens. |
| `tests/` | The pytest suite (see Tests). |
| `DESIGN.md` | The visual design: colours, type, spacing, components and the responsive layout. |
| `pytest.ini`, `requirements*.txt`, `ruff.toml` | Test, dependency and lint configuration. |

## Design decisions

For each decision I considered another option and picked what is best for a first version.

- **Money is stored as integer cents.** Decimals accumulate rounding errors in sums, and the totals and the budget bar need exact sums. Conversion happens only when reading the form and when displaying.
- **A month is derived from the date.** Expenses have no month column, so an expense can never sit in a month different from its date. Correcting a date moves it by itself. The cost is that a month is always a calendar month.
- **Categories have a fixed type** (Needs, Wants or Savings), and an expense takes its type from its category. Registering is one decision instead of two, and an expense can never lack a type. A category that does not fit one type is solved by creating two.
- **Category names are stored lowercase**, with whitespace collapsed, in one function. The database enforces uniqueness, so "Groceries" and "groceries" cannot coexist. Expense names are stored as typed and compared ignoring case.
- **Categories are archived, not deleted.** Past months keep the same totals, and Restore undoes a mistaken click. The database refuses to delete a category that has expenses.
- **Left to spend counts savings as spent.** Money set aside is no longer available to spend, so the figure matches the bank account when savings leave it.
- **Savings is a goal, not a cap.** Two buckets limit spending and the third pushes you to save, which is the point of the rule. It never turns red.
- **The category suggestion is plain SQL, with no AI.** It looks for the exact name, ignores archived categories, breaks ties by use and recency, and always asks for confirmation.
- **Security basics.** All SQL is parameterized, Jinja escapes output, deleting works only by POST, and the `next` and origin parameters are validated against open redirects.
- **Progressive enhancement.** Every page works without JavaScript; the scripts only make it nicer. The layout adapts to narrow screens, down to 320px.

## Tests

```powershell
pip install -r requirements-dev.txt
python -m pytest
```

The tests use a temporary database, so they never touch real data. They cover the euro/cent conversion and months, the budget rules, every page of the app, creating, editing, filtering and deleting expenses and categories, the monthly summary and its edge cases (empty months, month ends, over the income), emoji validation, security (injection payloads, escaped HTML, headers, safe redirects) and the demo database.

## Limitations and next steps

- There is no login and no CSRF protection. This is a deliberate choice for a local app for one person, and the first thing to add before it is shared.
- A month is a calendar month; income is one number per month.
- A category created by mistake can be renamed or archived, not deleted.
- Next: settings (default income, percentages, currency), recurring expenses, a calendar view of the month, and accounts for several people.
