-- Current schema for a new database. Amounts are integer cents; times are UTC.
CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    description TEXT NOT NULL,
    amount INTEGER NOT NULL CHECK(amount != 0),
    request_id TEXT NOT NULL UNIQUE DEFAULT (lower(hex(randomblob(16))))
);
PRAGMA user_version = 1;
