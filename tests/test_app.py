import tempfile
import unittest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import initialize, record, connect, snapshot, CHORES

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
        self.assertEqual(state['balance'], 3000)
        self.assertEqual(len(state['transactions']), 5)
        self.assertEqual(state['transactions'][-1]['balance'], 500)
    def test_deduction_and_duplicate_retry(self):
        self.chore()
        self.chore()
        payload = dict(type='deduction', amount=125, description='Book', request_id='b')
        state = record(self.path, payload)
        self.assertEqual(state['balance'], 375)
        self.assertEqual(record(self.path, payload), state)
        self.assertEqual(len(state['transactions']), 2)
    def test_invalid_deductions_do_not_change_balance(self):
        self.chore()
        for amount in [0, -1, 501, 1.5, True, '100']:
            with self.assertRaises(ValueError):
                record(self.path, dict(type='deduction', amount=amount, description='Toy', request_id=str(amount)))
        with connect(self.path) as db:
            self.assertEqual(snapshot(db)['balance'], 500)
    def test_exact_balance_and_invalid_chore(self):
        self.chore()
        self.assertEqual(record(self.path, dict(type='deduction', amount=500, description='Paid out', request_id='b'))['balance'], 0)
        with self.assertRaises(ValueError):
            self.chore('c', 'missing')

if __name__ == '__main__':
    unittest.main()
