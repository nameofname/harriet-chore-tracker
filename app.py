#!/usr/bin/env python3
"""Harriet's local chore tracker. Python standard library only."""
import argparse
import json
import sqlite3
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
CHORES = [("room", "Cleaning room", 500), ("playroom", "Cleaning play room", 1000),
          ("dishwasher", "Unloading dishwasher", 500), ("clothes", "Putting away clothes", 500),
          ("dog", "Picking up dog poops", 500)]


def connect(path):
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    return db


def initialize(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with connect(path) as db:
        db.execute("CREATE TABLE IF NOT EXISTS transactions (id INTEGER PRIMARY KEY, created_at TEXT NOT NULL, description TEXT NOT NULL, amount INTEGER NOT NULL CHECK(amount != 0), request_id TEXT NOT NULL UNIQUE)")


def snapshot(db):
    rows = db.execute("SELECT id, created_at, description, amount FROM transactions ORDER BY id").fetchall()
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
        db.execute('INSERT INTO transactions (created_at, description, amount, request_id) VALUES (?, ?, ?, ?)',
                   (datetime.now(timezone.utc).isoformat(), description, amount, request_id))
        return snapshot(db)


class Handler(BaseHTTPRequestHandler):
    def respond(self, status, body, content_type='application/json'):
        if content_type == 'application/json':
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
            self.respond(200, record(self.server.database, data))
        except (ValueError, UnicodeError) as exc:
            self.respond(400, {'error': str(exc)})
        except sqlite3.Error:
            self.respond(500, {'error': 'Could not save. Please try again.'})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=8000)
    parser.add_argument('--database', type=Path, default=ROOT / 'data' / 'chores.sqlite3')
    args = parser.parse_args()
    initialize(args.database)
    server = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    server.database = args.database
    print(f"Harriet's Chore Tracker: http://127.0.0.1:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
