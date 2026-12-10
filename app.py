#!/usr/bin/env python3
"""Harriet's local chore tracker. Python standard library only."""
import argparse
import json
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
CHORES = [("room", "Cleaning room", 300), ("playroom", "Cleaning play room", 600),
          ("dishwasher", "Unloading dishwasher", 300), ("clothes", "Putting away clothes", 300),
          ("dog", "Picking up dog poops", 300)]


def connect(path):
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    return db


def initialize(path):
    """Create a fresh database or atomically upgrade the original schema."""
    path.parent.mkdir(parents=True, exist_ok=True)
    schema = (ROOT / 'schema.sql').read_text()
    with connect(path) as db:
        version = db.execute('PRAGMA user_version').fetchone()[0]
        if version > 1:
            raise RuntimeError('This database requires a newer version of the app.')
        exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='transactions'").fetchone()
        if not exists:
            db.executescript('BEGIN IMMEDIATE;\n' + schema + '\nCOMMIT;')
        elif version == 0:
            # SQLite's backup API includes committed data even if WAL is enabled.
            from uuid import uuid4
            backup = path.with_name(path.name + '.before-v1-' + uuid4().hex + '.bak')
            with sqlite3.connect(backup) as destination:
                db.backup(destination)
            # All DDL and copying occur in one transaction; errors roll back.
            db.execute('BEGIN IMMEDIATE')
            db.execute('ALTER TABLE transactions RENAME TO transactions_old')
            db.execute(schema[:schema.index('PRAGMA user_version')])
            db.execute('INSERT INTO transactions SELECT id, created_at, description, amount, request_id FROM transactions_old')
            db.execute('DROP TABLE transactions_old')
            db.execute('PRAGMA user_version = 1')
            print(f'Database upgraded; backup saved to {backup}', flush=True)


def snapshot(db):
    rows = db.execute("SELECT id, created_at, description, amount, request_id FROM transactions ORDER BY id").fetchall()
    balance = 0
    transactions = []
    for row in rows:
        balance += row['amount']
        transactions.append(dict(row, balance=balance))
    return {'balance': balance, 'chores': [dict(id=i, name=n, amount=a) for i, n, a in CHORES], 'transactions': transactions[::-1]}


def record(path, data):
    request_id = data.get('request_id')
    if not isinstance(request_id, str) or not 1 <= len(request_id) <= 100:
        raise ValueError('A valid request ID is required.')
    if data.get('type') == 'chore':
        chore = next((c for c in CHORES if c[0] == data.get('chore_id')), None)
        if not chore:
            raise ValueError('Choose a valid chore.')
        _, description, amount = chore
    elif data.get('type') == 'deduction':
        amount = data.get('amount')
        description = data.get('description', '')
        if type(amount) is not int or not 0 < amount <= 100000000:
            raise ValueError('Enter a positive amount with at most two decimal places.')
        if not isinstance(description, str) or not 1 <= len(description.strip()) <= 200:
            raise ValueError('Add a description of up to 200 characters.')
        description, amount = description.strip(), -amount
    else:
        raise ValueError('Choose a valid transaction type.')
    with connect(path) as db:
        db.execute('BEGIN IMMEDIATE')
        if db.execute('SELECT 1 FROM transactions WHERE request_id = ?', (request_id,)).fetchone():
            return snapshot(db)
        balance = db.execute('SELECT COALESCE(SUM(amount), 0) FROM transactions').fetchone()[0]
        if balance + amount < 0:
            raise ValueError('That amount is more than the available balance.')
        db.execute('INSERT INTO transactions (description, amount, request_id) VALUES (?, ?, ?)',
                   (description, amount, request_id))
        return snapshot(db)


def delete_transaction(path, data):
    transaction_id = data.get('transaction_id')
    key = data.get('transaction_key')
    if type(transaction_id) is not int or transaction_id <= 0 or not isinstance(key, str) or not key:
        raise ValueError('Choose a valid transaction to delete.')
    with connect(path) as db:
        db.execute('BEGIN IMMEDIATE')
        # Match the unique key too: SQLite can reuse a deleted row's numeric ID.
        # Repeated delete requests are harmless, including after a lost response.
        db.execute('DELETE FROM transactions WHERE id = ? AND request_id = ?', (transaction_id, key))
        return snapshot(db)


class Handler(BaseHTTPRequestHandler):
    def respond(self, status, body, content_type='application/json'):
        if content_type == 'application/json':
            if 'balance' in body:
                body = dict(body, dev=getattr(self.server, 'dev', False))
            body = json.dumps(body).encode()
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == '/api/state':
            with connect(self.server.database) as db:
                self.respond(200, snapshot(db))
            return
        assets = {'/': ('index.html', 'text/html; charset=utf-8'), '/app.js': ('app.js', 'text/javascript; charset=utf-8'), '/style.css': ('style.css', 'text/css; charset=utf-8')}
        if path not in assets:
            self.respond(404, {'error': 'Not found'})
            return
        filename, mime = assets[path]
        self.respond(200, (ROOT / 'static' / filename).read_bytes(), mime)

    def do_POST(self):
        if self.path != '/api/transactions':
            self.respond(404, {'error': 'Not found'})
            return
        # JSON-only requests and same-origin checks prevent cross-site form writes.
        origin = self.headers.get('Origin')
        if origin and origin != 'http://' + self.headers.get('Host', ''):
            self.respond(403, {'error': 'Request origin is not allowed.'})
            return
        if self.headers.get('Content-Type', '').split(';')[0] != 'application/json':
            self.respond(415, {'error': 'Send JSON.'})
            return
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= 4096:
                raise ValueError('Invalid request size.')
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError('Invalid transaction.')
            operation = delete_transaction if data.get('type') == 'delete' else record
            self.respond(200, operation(self.server.database, data))
        except (ValueError, UnicodeError) as exc:
            self.respond(400, {'error': str(exc)})
        except sqlite3.Error:
            self.respond(500, {'error': 'Could not save. Please try again.'})


def parse_args(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, help='Port (default: 8000, or 8001 with --dev)')
    database_mode = parser.add_mutually_exclusive_group()
    database_mode.add_argument('--dev', action='store_true', help='Use the separate test database and default port 8001')
    database_mode.add_argument('--database', type=Path)
    parser.add_argument('--init-db', action='store_true', help='Create or migrate the database without starting the server')
    args = parser.parse_args(argv)
    if args.port is None:
        args.port = 8001 if args.dev else 8000
    if args.database is None:
        args.database = ROOT / 'data' / ('chores-dev.sqlite3' if args.dev else 'chores.sqlite3')
    return args


def main():
    args = parse_args()
    if args.dev and args.database.exists() and (ROOT / 'data' / 'chores.sqlite3').exists():
        if args.database.samefile(ROOT / 'data' / 'chores.sqlite3'):
            raise RuntimeError('The dev database must not link to the real database.')
    initialize(args.database)
    if args.init_db:
        print(f'Database ready: {args.database}')
        return
    server = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    server.database = args.database
    server.dev = args.dev
    print(f"Database: {args.database} ({'TEST MODE' if args.dev else 'normal mode'})", flush=True)
    print(f"Harriet's Chore Tracker: http://127.0.0.1:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
