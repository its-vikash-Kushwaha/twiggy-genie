import sqlite3
from contextlib import closing

from backend.config import DB_PATH, ROOT
from backend.import_dataset import import_dataset

def connect():
    db = sqlite3.connect(DB_PATH, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON')
    return db

def initialize():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with closing(connect()) as db:
        has_catalogue = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='restaurants'").fetchone()
    if not has_catalogue:
        import_dataset(ROOT / 'twiggy_genie_v1', DB_PATH)
    with closing(connect()) as db:
        db.executescript('''
        CREATE TABLE IF NOT EXISTS users (id TEXT PRIMARY KEY, email TEXT UNIQUE, password_hash TEXT, profile TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS sessions (token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE, expires_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS cart_items (user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE, dish_id TEXT NOT NULL REFERENCES dishes(id), quantity INTEGER NOT NULL CHECK(quantity>0 AND quantity<=20), PRIMARY KEY(user_id,dish_id));
        CREATE TABLE IF NOT EXISTS confirmations (id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), snapshot TEXT NOT NULL, expires_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS orders (id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), items_json TEXT NOT NULL, total REAL NOT NULL, created_at TEXT NOT NULL, cancelled INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS genie_chats (user_id TEXT PRIMARY KEY REFERENCES users(id), history TEXT NOT NULL DEFAULT '[]');
        CREATE TABLE IF NOT EXISTS genie_pending (user_id TEXT PRIMARY KEY REFERENCES users(id), confirmation_id TEXT NOT NULL, stage TEXT NOT NULL, high_total INTEGER NOT NULL);
        ''')
        db.commit()
