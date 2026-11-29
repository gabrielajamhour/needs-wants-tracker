from db import DEFAULT_DB_PATH, create_db

create_db(DEFAULT_DB_PATH)  # Safe to run again: the schema and the seed skip what already exists
print("Database created in", DEFAULT_DB_PATH)
