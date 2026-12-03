# Needs/Wants Tracker

A web app to track personal spending against the **50/30/20 rule**, built with Flask and SQLite.

Register an expense in a few seconds and always see, on the first screen, how much you can still spend this month.

![Monthly summary](docs/summary.png)

**Python · Flask · SQLite · Jinja · JavaScript · pytest** · [Latest release: v1.0.0](https://github.com/gabrielajamhour/needs-wants-tracker/releases)

---

## Why I built it

I used to track my spending in Notion. It worked, but every month I had to link each expense to that month and to a month-specific category, and the totals were something I maintained by hand. Needs/Wants Tracker replaces that routine with a tool that does the bookkeeping itself.

The app splits a month's income into three buckets:

- **Needs** (50%) and **Wants** (30%) are *caps*. Going over one is flagged.
- **Savings** (20%) is a *goal*. Saving more than planned is never treated as a problem.

**Left to spend** is the month's income minus everything registered that month, savings included.

## Features

- **Monthly summary**: income, Left to spend, a bar showing where the income went, and one column per bucket with its limit, what was spent and what is left, grouped by category. A new month starts from the previous month's income.
- **Expenses list**: month navigation, filters by category, type and text. Editing or deleting an expense returns you to the same filtered list.
- **Quick entry with category suggestions**: when an expense name has been used before, the app suggests the category you used most for it. It never applies it on its own: you confirm.
- **Custom categories**: 19 defaults plus your own, with an emoji picker. Categories can be renamed and archived, never deleted, so past months keep their totals.
- **Works on desktop and mobile**: the layout adapts down to 320px, and every page works without JavaScript.

The interface is in English and uses European formats: a decimal comma (`12,50`) and dates as `dd/mm/yyyy`.

## Highlights

- **200+ automated tests** with pytest, covering the budget rules, every page, edge cases (empty months, month ends, spending over the income) and security (injection payloads, escaped HTML, headers, safe redirects).
- **Exact money handling**: amounts are stored as integer cents, so sums never accumulate rounding errors.
- **Budget logic kept separate from Flask** (`budget.py`), which makes it easy to test.
- **Tested with a real user** on mobile before release; the findings shaped the v1 layout and the v2 roadmap.
- **Own visual identity**, documented in [`DESIGN.md`](DESIGN.md): colours, type, spacing, components and the responsive layout.

## Design decisions

For each decision I considered another option and picked what is best for a first version.

- **Money is stored as integer cents.** Decimals accumulate rounding errors in sums, and the totals and the budget bar need exact sums. Conversion happens only when reading the form and when displaying.
- **A month is derived from the date.** Expenses have no month column, so an expense can never sit in a month different from its date. Correcting a date moves it by itself. The cost is that a month is always a calendar month.
- **Categories have a fixed type** (Needs, Wants or Savings), and an expense takes its type from its category. Registering is one decision instead of two, and an expense can never lack a type.
- **Category names are stored lowercase**, with whitespace collapsed, in one function. The database enforces uniqueness, so "Groceries" and "groceries" cannot coexist.
- **Categories are archived, not deleted.** Past months keep the same totals, and Restore undoes a mistaken click.
- **Left to spend counts savings as spent.** Money set aside is no longer available to spend, so the figure matches the bank account when savings leave it.
- **Savings is a goal, not a cap.** Two buckets limit spending and the third pushes you to save, which is the point of the rule. It never turns red.
- **The category suggestion is plain SQL, with no AI.** It looks for the exact name, ignores archived categories, breaks ties by use and recency, and always asks for confirmation.
- **Security basics.** All SQL is parameterized, Jinja escapes output, deleting works only by POST, redirect parameters are validated, and every form carries a CSRF token.
- **Progressive enhancement.** Every page works without JavaScript; the scripts only make it nicer.

## Run it locally

You need Python 3 (developed with Python 3.14). The commands below are for PowerShell on Windows; on macOS or Linux, activate the environment with `source .venv/bin/activate`.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python init_db.py
```

Create a `.env` file in the project folder (it is ignored by Git) with a secret key and the hash of the password that unlocks the app:

```powershell
python -c "import secrets; print(secrets.token_hex(32))"
python -c "from getpass import getpass; from werkzeug.security import generate_password_hash; print(generate_password_hash(getpass()))"
```

```
SECRET_KEY='paste-the-key'
APP_PASSWORD_HASH='paste-the-whole-hash'
```

Then run `flask run` and open http://127.0.0.1:5000. `init_db.py` creates `instance/tracker.db` with the default categories and no expenses.

To try it with three months of sample data:

```powershell
python seed_demo.py
$env:TRACKER_DB = "$PWD\instance\demo.db"
flask run
```

`TRACKER_DB` chooses the database file. Online, `APP_ENV=production` turns on the HTTPS-only cookie and header

### Run the tests

```powershell
pip install -r requirements-dev.txt
python -m pytest
```

The tests use a temporary database, so they never touch real data.

<details>
<summary><b>Project structure</b></summary>

| File | What it does |
|---|---|
| `app.py` | The Flask routes and the rules around them: expenses, categories, the monthly summary, the category suggestion, form validation and the safe redirect (`next`). |
| `budget.py` | The 50/30/20 rules: limits per bucket, usage, over-the-cap status and the income bar. No Flask, so it is easy to test. |
| `db.py` | One SQLite connection per request, with foreign keys on. |
| `helpers.py` | Euros to cents and back (European format), dates and months, and emoji validation by Unicode grapheme. |
| `schema.sql`, `seed.sql` | The three tables (`categories`, `expenses`, `budgets`) with constraints and indexes, and the default categories. |
| `init_db.py`, `seed_demo.py` | Create the real database and the demo database. |
| `templates/` | The Jinja templates: layout, summary, expenses, expense form, categories and small partials. |
| `static/styles.css` | All the styles, built on the tokens in `DESIGN.md`. |
| `static/*.js` | Small optional enhancements: category suggestion, month picker, auto-applied filters, delete dialog, emoji picker, expense draft and fading flash messages. |
| `tests/` | The pytest suite. |

</details>

## Roadmap

- **v1.0.0** (released): the version submitted as my CS50x final project.
- **v2** (in progress): the version I use day to day. Settings page (income and percentages), recurring and subscription expenses, limits per category, CSRF protection.
- **v3** (planned): accounts for several people, so the app can be shared.

**Current limitations:** there is no login yet. That is a deliberate choice for a local app for one person, and the first thing to add before it is shared.

## Context

Built as my final project for [CS50x](https://cs50.harvard.edu/x/), Harvard's Introduction to Computer Science (completed November 2026).
