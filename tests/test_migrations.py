import sqlite3

import pytest

import db
from db import BASE, create_db, migrate


def old_database(path):
    """Create a database as it was before any migration (schema.sql and seed.sql only)."""
    conn = sqlite3.connect(path)
    conn.executescript((BASE / "schema.sql").read_text(encoding="utf-8"))
    conn.executescript((BASE / "seed.sql").read_text(encoding="utf-8"))
    return conn


def latest_version():
    """Return the number of the newest migration file."""
    return max(int(path.name[:4]) for path in db.MIGRATIONS_DIR.glob("[0-9][0-9][0-9][0-9]_*.sql"))


def test_new_database_is_at_the_latest_version(tmp_path):
    """Verify that create_db applies every migration."""
    path = tmp_path / "new.db"
    create_db(path)
    conn = sqlite3.connect(path)
    try:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == latest_version()
        columns = [row[1] for row in conn.execute("PRAGMA table_info(expenses)")]
        assert "recurring_id" in columns
    finally:
        conn.close()


def test_old_database_keeps_its_data(tmp_path):
    """Verify that migrating an existing database keeps its expenses."""
    conn = old_database(tmp_path / "old.db")
    try:
        conn.execute(
            "INSERT INTO expenses (name, amount_cents, date, category_id) "
            "VALUES ('Mercado', 358, '2026-11-11', 1)"
        )
        conn.commit()
        assert migrate(conn) == latest_version()
        row = conn.execute("SELECT name, recurring_id FROM expenses").fetchone()
        assert row == ("Mercado", None)
    finally:
        conn.close()


def test_migrate_twice_changes_nothing(tmp_path):
    """Verify that running the migrations again is safe."""
    conn = old_database(tmp_path / "old.db")
    try:
        first = migrate(conn)
        assert migrate(conn) == first
    finally:
        conn.close()


def test_failed_migration_is_undone(tmp_path, monkeypatch):
    """Verify that a migration with an error leaves the database as it was."""
    folder = tmp_path / "migrations"
    folder.mkdir()
    (folder / "0001_broken.sql").write_text(
        "CREATE TABLE half_done (x);\nINSERT INTO missing_table VALUES (1);", encoding="utf-8"
    )
    monkeypatch.setattr(db, "MIGRATIONS_DIR", folder)

    conn = old_database(tmp_path / "old.db")
    try:
        with pytest.raises(sqlite3.OperationalError):
            migrate(conn)
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 0
        tables = [row[0] for row in conn.execute("SELECT name FROM sqlite_master")]
        assert "half_done" not in tables
    finally:
        conn.close()
