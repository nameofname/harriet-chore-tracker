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
