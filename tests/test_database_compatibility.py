import hashlib
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

from backend import auth, carts, database, orders
from backend.import_dataset import ROOT, import_dataset


class ExistingDatabaseTest(unittest.TestCase):
    def test_existing_commerce_data_survives_repeated_startup(self):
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
                    CREATE TABLE confirmations (id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), snapshot TEXT NOT NULL, expires_at TEXT NOT NULL);
                    CREATE TABLE orders (id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), items_json TEXT NOT NULL, total REAL NOT NULL, created_at TEXT NOT NULL, cancelled INTEGER NOT NULL DEFAULT 0);
                    ''')
                    db.execute('INSERT INTO users VALUES (?,?,?,?)', ('existing-user', None, None, json.dumps(profile)))
                    expires = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
                    db.execute('INSERT INTO sessions VALUES (?,?,?)', (hashlib.sha256(token.encode()).hexdigest(), 'existing-user', expires))
                    db.execute('INSERT INTO cart_items VALUES (?,?,?)', ('existing-user','D0001',2))
                    db.execute('INSERT INTO confirmations VALUES (?,?,?,?)', ('existing-confirmation', 'existing-user', 'saved snapshot', expires))
                    created_at = datetime.now(timezone.utc).isoformat()
                    db.execute('INSERT INTO orders VALUES (?,?,?,?,?,?)', ('existing-order', 'existing-user', '[]', 149.50, created_at, 1))
                database.initialize()
                database.initialize()
                user = auth.current_user('Bearer '+token)
                self.assertEqual(user['id'], 'existing-user')
                self.assertEqual(carts.view_cart(user)['items'][0]['qty'], 2)
                order = orders.track_order_for(user, 'existing-order')
                self.assertEqual((order['status'], order['total']), ('CANCELLED', 149.50))
                with closing(database.connect()) as db:
                    self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])
                    self.assertEqual(db.execute('SELECT snapshot FROM confirmations WHERE id=?', ('existing-confirmation',)).fetchone()['snapshot'], 'saved snapshot')
                    self.assertEqual([row['version'] for row in db.execute('SELECT version FROM schema_migrations ORDER BY version')], [1, 2, 3])
                    self.assertIn('idx_confirmations_user', {row['name'] for row in db.execute('PRAGMA index_list(confirmations)')})
        finally:
            database.DB_PATH = previous


if __name__ == '__main__':
    unittest.main()
