import hashlib
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

from backend import auth, carts, database
from backend.import_dataset import ROOT, import_dataset


class ExistingDatabaseTest(unittest.TestCase):
    def test_existing_users_sessions_and_carts_survive_initialization(self):
        previous = database.DB_PATH
        try:
            with tempfile.TemporaryDirectory() as directory:
                database.DB_PATH = Path(directory) / 'existing.db'
                import_dataset(ROOT / 'twiggy_genie_v1', database.DB_PATH)
                token = 'local-test-token'
                profile = {'diet':'veg', 'allergens':[], 'city':'Bengaluru', 'budget':500, 'address':'', 'latitude':None, 'longitude':None}
                with closing(sqlite3.connect(database.DB_PATH)) as db, db:
                    db.executescript('''
                    CREATE TABLE users (id TEXT PRIMARY KEY, email TEXT UNIQUE, password_hash TEXT, profile TEXT NOT NULL);
                    CREATE TABLE sessions (token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE, expires_at TEXT NOT NULL);
                    CREATE TABLE cart_items (user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE, dish_id TEXT NOT NULL REFERENCES dishes(id), quantity INTEGER NOT NULL CHECK(quantity>0 AND quantity<=20), PRIMARY KEY(user_id,dish_id));
                    ''')
                    db.execute('INSERT INTO users VALUES (?,?,?,?)', ('existing-user', None, None, json.dumps(profile)))
                    expires = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
                    db.execute('INSERT INTO sessions VALUES (?,?,?)', (hashlib.sha256(token.encode()).hexdigest(), 'existing-user', expires))
                    db.execute('INSERT INTO cart_items VALUES (?,?,?)', ('existing-user','D0001',2))
                database.initialize()
                user = auth.current_user('Bearer '+token)
                self.assertEqual(user['id'], 'existing-user')
                self.assertEqual(carts.view_cart(user)['items'][0]['qty'], 2)
                with closing(database.connect()) as db:
                    self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])
                    self.assertIsNotNone(db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='confirmations'").fetchone())
        finally:
            database.DB_PATH = previous


if __name__ == '__main__':
    unittest.main()
