import sqlite3


def test_backup_is_a_copy_of_the_database(client, add_expense, tmp_path):
    """Verify that the backup is a valid database file with the current data."""
    add_expense(name="Mercado")
    response = client.get("/backup")

    assert response.status_code == 200
    assert "tracker-2026-11-15.db" in response.headers["Content-Disposition"]
    assert response.headers["Cache-Control"] == "no-store"
    assert response.data.startswith(b"SQLite format 3")

    copy_path = tmp_path / "copy.db"
    copy_path.write_bytes(response.data)
    conn = sqlite3.connect(copy_path)
    try:
        names = [row[0] for row in conn.execute("SELECT name FROM expenses")]
    finally:
        conn.close()
    assert names == ["Mercado"]


def test_backup_needs_the_password(client, app):
    """Verify that a locked visitor cannot download the database."""
    app.config["REQUIRE_PASSWORD"] = True
    response = client.get("/backup")
    assert response.status_code == 302
    assert response.headers["Location"].startswith("/unlock")


def test_footer_links_to_the_backup(client):
    """Verify that every page offers the backup download."""
    assert b'href="/backup"' in client.get("/").data
