# Harriet’s Chore Tracker

A local website with a SQLite transaction ledger. Requires Python 3.9 or newer; no packages to install.

## Start

In a terminal in this folder, run:

```sh
python3 app.py
```

Open http://127.0.0.1:8000 in your browser. Stop with Ctrl+C. Restart with the same command; saved transactions remain. To use a different port: `python3 app.py --port 8001`.

Click a chore’s earnings button once each time it is completed. Use the deduction form to record money spent or paid out. Deductions require a description and cannot exceed the available balance. Chores can be completed multiple times. The ledger shows local dates and times, newest first, with the balance after each transaction.

## Data and backup

The database is created automatically at `data/chores.sqlite3`. It is independent of browser storage. To back up, stop the server and copy this file somewhere safe. To restore, stop the server and replace the database with your backup. Keep the database with this app when moving computers.

The server listens only on this computer (127.0.0.1). There are no accounts or remote syncing. A phone-sized browser layout is supported, but another device cannot connect to this loopback-only server.

Default chore amounts are in `CHORES` in `app.py`, in cents. Editing those and restarting changes future earnings only; historical transactions retain their original amounts. Money is stored as integer cents, and the balance is calculated from the ledger.

## Checks

```sh
python3 -m unittest discover -s tests -v
```

## Schema, migrations, and starting over

`schema.sql` is the schema for a fresh database. `initialize()` in `app.py` creates it automatically and upgrades older databases on startup. Schema versions are tracked with SQLite's `PRAGMA user_version`. The v1 migration preserves every existing transaction and creates a uniquely named `.bak` file next to the database before rebuilding the table.

Create or migrate the database without starting the website:

```sh
python3 app.py --init-db
```

To start over, stop the server and close any database editor. Move `data/chores.sqlite3` to a backup location, then run the command above (or start the app normally). A new database starts at $0. Keep the old file if you may want to restore its history. Do not move an open database or separate it from active `-wal`/`-shm` files.

You can also create a separate fresh database without touching the current one:

```sh
python3 app.py --init-db --database data/fresh.sqlite3
python3 app.py --database data/fresh.sqlite3
```

Both `created_at` (UTC) and `request_id` now have database defaults. To add an opening balance manually in a SQL editor:

```sql
INSERT INTO transactions (description, amount)
VALUES ('Opening balance', 500);
```

This adds $5 to the existing balance; it does not replace the balance. Save/commit editor changes before refreshing the site. The app still supplies request IDs for retry protection. All database files and backups under `data/` remain excluded from Git.

## Desktop launcher (macOS)

Double-click `Harriet’s Chore Tracker.command` to start the server if needed and open the tracker in your default browser. It resolves symlinks, so you can place a symlink on your Desktop:

```sh
ln -s "$HOME/projects/harriet-chore-tracker/Harriet’s Chore Tracker.command" "$HOME/Desktop/Harriet’s Chore Tracker.command"
```

The launcher opens Terminal, but the server runs in the background; you can close that Terminal window afterward. The server stops when your Mac shuts down. Startup output is saved to `data/server.log`, excluded from Git. If port 8000 is occupied by another app, the launcher reports an error rather than stopping that app. Python 3 must be available on your PATH.

## Correcting transactions and repeat clicks

After a successful chore completion, its button shows a 10-second countdown. Other chores remain available. The cooldown is per browser tab and survives refreshing that tab; it is an accidental-click guard, not a server-enforced limit.

Each history row has a Delete button with confirmation. Deletion permanently removes the transaction and recalculates the current and historical balances. Deleting earnings that have already been spent can make the balance negative; this reflects the remaining ledger. Back up the database if you may need to recover deleted records.

## Test mode

Run a separate test instance with:

```sh
python3 app.py --dev
```

Open http://127.0.0.1:8001. A **TEST MODE** banner and browser title distinguish it from the real tracker. Test mode starts at $0 and uses `data/chores-dev.sqlite3`; test transactions persist across restarts. The normal app continues to use `data/chores.sqlite3` on port 8000. Both instances can run at the same time, and the Desktop launcher still opens the normal app.

`python3 app.py --dev --init-db` creates the test database without starting the server. To reset test data, stop the test server, close database editors, and move `data/chores-dev.sqlite3` aside; starting with `--dev` creates a new empty database. Do not move an open database or its active sidecar files. The test database is excluded from Git.

You can override the test port with `--dev --port 8002`. `--dev` and `--database` cannot be combined, to prevent accidentally selecting the real database in test mode.
