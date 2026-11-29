import sqlite3

from db import create_db
from seed_demo import MONTHS, create_demo_db


def test_demo_db_is_consistent(tmp_path):
    """Verify that the demo database contains consistent sample data for all months."""
    path = create_demo_db(tmp_path / "demo.db")
    conn = sqlite3.connect(path)
    try:
        months = {r[0] for r in conn.execute("SELECT DISTINCT substr(date, 1, 7) FROM expenses")}
        assert months == set(MONTHS)
        assert conn.execute("SELECT COUNT(*) FROM budgets").fetchone()[0] == len(MONTHS)
        assert conn.execute("SELECT MIN(amount_cents) FROM expenses").fetchone()[0] > 0
    finally:
        conn.close()


def test_demo_summary_flags_only_november(app, client, tmp_path):
    """Verify that only November's demo summary displays an above-limit warning."""
    app.config["DATABASE"] = create_demo_db(tmp_path / "demo.db")
    assert "over the limit" in client.get("/?month=2026-10").data.decode()
    assert "over the limit" not in client.get("/?month=2026-08").data.decode()


def test_create_db_can_run_twice_without_duplicating_categories(tmp_path):
    """Verify that creating a database again keeps one copy of each default category."""
    path = tmp_path / "new" / "tracker.db"
    create_db(path)
    create_db(path)
    conn = sqlite3.connect(path)
    try:
        assert conn.execute("SELECT COUNT(*) FROM categories").fetchone()[0] == 19
        assert conn.execute("SELECT COUNT(*) FROM expenses").fetchone()[0] == 0
    finally:
        conn.close()
