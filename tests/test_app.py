import sqlite3
from datetime import datetime
import tempfile
import unittest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import initialize, record, connect, snapshot, CHORES, delete_transaction, parse_args

class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / 'test.sqlite3'
        initialize(self.path)
    def tearDown(self):
        self.temp.cleanup()
    def chore(self, key='a', chore='room'):
        return record(self.path, dict(type='chore', chore_id=chore, request_id=key))
    def test_all_chores_and_restart(self):
        for key, _, amount in CHORES:
            self.chore(key, key)
        initialize(self.path)
        with connect(self.path) as db:
            state = snapshot(db)
        self.assertEqual(state['balance'], 1800)
        self.assertEqual(len(state['transactions']), 5)
        self.assertEqual(state['transactions'][-1]['balance'], 300)
    def test_deduction_and_duplicate_retry(self):
        self.chore()
        self.chore()
        payload = dict(type='deduction', amount=125, description='Book', request_id='b')
        state = record(self.path, payload)
        self.assertEqual(state['balance'], 175)
        self.assertEqual(record(self.path, payload), state)
        self.assertEqual(len(state['transactions']), 2)
    def test_invalid_deductions_do_not_change_balance(self):
        self.chore()
        for amount in [0, -1, 301, 1.5, True, '100']:
            with self.assertRaises(ValueError):
                record(self.path, dict(type='deduction', amount=amount, description='Toy', request_id=str(amount)))
        with connect(self.path) as db:
            self.assertEqual(snapshot(db)['balance'], 300)
    def test_exact_balance_and_invalid_chore(self):
        self.chore()
        self.assertEqual(record(self.path, dict(type='deduction', amount=300, description='Paid out', request_id='b'))['balance'], 0)
        with self.assertRaises(ValueError):
            self.chore('c', 'missing')

    def test_delete_earnings_and_deductions(self):
        state = self.chore()
        earning = state['transactions'][0]
        state = record(self.path, dict(type='deduction', amount=125, description='Book', request_id='b'))
        spending = state['transactions'][0]
        state = delete_transaction(self.path, dict(transaction_id=earning['id'], transaction_key=earning['request_id']))
        self.assertEqual(state['balance'], -125)
        self.assertEqual(state['transactions'][0]['balance'], -125)
        state = delete_transaction(self.path, dict(transaction_id=spending['id'], transaction_key=spending['request_id']))
        self.assertEqual(state['balance'], 0)
        self.assertEqual(state['transactions'], [])
        initialize(self.path)
        with connect(self.path) as db:
            self.assertEqual(snapshot(db)['transactions'], [])

    def test_delete_retry_does_not_delete_reused_id(self):
        original = self.chore()['transactions'][0]
        payload = dict(transaction_id=original['id'], transaction_key=original['request_id'])
        delete_transaction(self.path, payload)
        new = self.chore('new')['transactions'][0]
        self.assertEqual(new['id'], original['id'])
        self.assertEqual(delete_transaction(self.path, payload)['balance'], 300)
        with self.assertRaises(ValueError):
            delete_transaction(self.path, dict(transaction_id='1', transaction_key='new'))

    def test_dev_configuration_and_database_isolation(self):
        normal, dev = parse_args([]), parse_args(['--dev'])
        self.assertEqual(normal.port, 8000)
        self.assertEqual(dev.port, 8001)
        self.assertEqual(dev.database.name, 'chores-dev.sqlite3')
        self.assertNotEqual(normal.database, dev.database)
        self.assertEqual(parse_args(['--dev', '--port', '8123']).port, 8123)
        self.chore()
        test_path = Path(self.temp.name) / dev.database.name
        initialize(test_path)
        state = record(test_path, dict(type='chore', chore_id='playroom', request_id='dev'))
        self.assertEqual(state['balance'], 600)
        row = state['transactions'][0]
        delete_transaction(test_path, dict(transaction_id=row['id'], transaction_key=row['request_id']))
        with connect(self.path) as db:
            self.assertEqual(snapshot(db)['balance'], 300)

    def test_database_defaults(self):
        with connect(self.path) as db:
            db.execute("INSERT INTO transactions (description, amount) VALUES ('Opening balance', 500)")
            db.execute("INSERT INTO transactions (description, amount) VALUES ('Gift', 100)")
            rows = db.execute('SELECT * FROM transactions').fetchall()
        self.assertEqual(len(rows[0]['request_id']), 32)
        self.assertNotEqual(rows[0]['request_id'], rows[1]['request_id'])
        self.assertIsNotNone(datetime.fromisoformat(rows[0]['created_at'].replace('Z', '+00:00')).tzinfo)

    def test_legacy_migration_preserves_records_and_backup(self):
        legacy = Path(self.temp.name) / 'legacy.sqlite3'
        with sqlite3.connect(legacy) as db:
            db.execute("CREATE TABLE transactions (id INTEGER PRIMARY KEY, created_at TEXT NOT NULL, description TEXT NOT NULL, amount INTEGER NOT NULL CHECK(amount != 0), request_id TEXT NOT NULL UNIQUE)")
            db.execute("INSERT INTO transactions VALUES (7, '2026-12-01T12:00:00+00:00', 'Original', 500, 'original-key')")
            original = db.execute('SELECT * FROM transactions').fetchall()
        initialize(legacy)
        initialize(legacy)
        with sqlite3.connect(legacy) as db:
            self.assertEqual(db.execute('SELECT * FROM transactions').fetchall(), original)
            self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0], 1)
            db.execute("INSERT INTO transactions (description, amount) VALUES ('New', 100)")
            self.assertEqual(db.execute('SELECT SUM(amount) FROM transactions').fetchone()[0], 600)
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("INSERT INTO transactions (description, amount) VALUES ('Zero', 0)")
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("INSERT INTO transactions (description, amount, request_id) VALUES ('Duplicate', 100, 'original-key')")
        backups = list(legacy.parent.glob('legacy.sqlite3.before-v1-*.bak'))
        self.assertEqual(len(backups), 1)
        with sqlite3.connect(backups[0]) as db:
            self.assertEqual(db.execute('SELECT * FROM transactions').fetchall(), original)

if __name__ == '__main__':
    unittest.main()
