# Connection between Flask application and the SQLite database

import sqlite3
from pathlib import Path

from flask import current_app, g

# 'g' is a special object provided by Flask for storing temporary information
# during the processing of a request or an application context.

BASE = Path(__file__).parent
DEFAULT_DB_PATH = BASE / "instance" / "tracker.db"


def create_db(path):
    """Create a database file with the schema and the default categories."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    try:
        conn.executescript((BASE / "schema.sql").read_text(encoding="utf-8"))
        conn.executescript((BASE / "seed.sql").read_text(encoding="utf-8"))
        conn.commit()
    finally:
        conn.close()


# Open connection
def get_db():
    """Open and return the SQLite connection for the current application context."""
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])  # Establish the connection to the db
        g.db.row_factory = sqlite3.Row  # Access the values either by index or by column name
        # (e.g. {"id": 1, "name": "Rent", "type": "needs"}
        # instead of [(1, "Rent", "needs")])
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


# Close connection
def close_db(error=None):
    """Close the SQLite connection when the application context ends."""
    db = g.pop("db", None)  # Look for a property called db within g;
    # if it doesn't exist, return None
    if db is not None:  # If it exists, close connection
        db.close()
