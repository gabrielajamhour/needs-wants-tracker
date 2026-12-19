# Bring an existing database up to date (run it after every git pull on the server)

import os
import sqlite3
import sys
from pathlib import Path

from db import DEFAULT_DB_PATH, migrate

path = Path(os.environ.get("TRACKER_DB", DEFAULT_DB_PATH))

if not path.exists():  # sqlite3.connect would silently create an empty file
    sys.exit(f"{path} does not exist. Create it with init_db.py first.")

conn = sqlite3.connect(path)
try:
    print(f"{path} is at version {migrate(conn)}")
finally:
    conn.close()
