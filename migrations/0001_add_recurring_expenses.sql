-- Templates for expenses that repeat every month (rent, subscriptions)
CREATE TABLE recurring_expenses (
    id            INTEGER PRIMARY KEY,
    name          TEXT NOT NULL,
    amount_cents  INTEGER NOT NULL CHECK (amount_cents > 0),
    day           INTEGER CHECK (day BETWEEN 1 AND 31), -- NULL: the day it is added
    category_id   INTEGER NOT NULL REFERENCES categories (id) ON DELETE RESTRICT,
    is_active     INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1))
);

-- Which template an expense came from (NULL for expenses typed by hand)
ALTER TABLE expenses ADD COLUMN recurring_id INTEGER
    REFERENCES recurring_expenses (id) ON DELETE SET NULL;

CREATE INDEX idx_expenses_recurring ON expenses (recurring_id);