import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from backend.import_dataset import ROOT, import_dataset

class ImportTest(unittest.TestCase):
    def test_catalogue_and_repeat_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'test.db'
            for _ in range(2):
                self.assertEqual(import_dataset(ROOT / 'twiggy_genie_v1', path), (120, 3000))
            with closing(sqlite3.connect(path)) as db:
                self.assertEqual(db.execute('SELECT COUNT(*) FROM restaurants').fetchone()[0], 120)
                self.assertEqual(db.execute('SELECT COUNT(*) FROM dishes').fetchone()[0], 3000)
                self.assertEqual(db.execute('SELECT restaurant_id FROM dishes WHERE id=?', ('D0001',)).fetchone(), ('R001',))
                self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])

if __name__ == '__main__':
    unittest.main()
