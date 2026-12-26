import sqlite3
import os
import json
from contextlib import closing

from backend.config import DB_PATH, ROOT
from backend.import_dataset import import_dataset, SCHEMA

# Serializes commerce writes across serverless instances, like SQLite's
# BEGIN IMMEDIATE. The transaction-scoped lock is released on commit/rollback.
_WRITE_LOCK = 742361219

CART_BUDGET_SCHEMA = '''
CREATE TABLE IF NOT EXISTS cart_budgets (
    user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    max_total REAL NOT NULL CHECK(max_total >= 0)
);
'''

GROUP_SCHEMA = '''
CREATE TABLE IF NOT EXISTS group_orders (
    id TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    restaurant_id TEXT NOT NULL REFERENCES restaurants(id), expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS group_items (
    group_id TEXT NOT NULL REFERENCES group_orders(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    dish_id TEXT NOT NULL REFERENCES dishes(id),
    quantity INTEGER NOT NULL CHECK(quantity > 0 AND quantity <= 20),
    PRIMARY KEY(group_id, user_id, dish_id)
);
'''

class PostgresConnection:
    def __init__(self, connection):
        self.connection = connection
        # SET LOCAL remains scoped to this transaction through transaction pools.
        self.connection.execute('SET LOCAL search_path TO twiggy')
    def execute(self, sql, parameters=()):
        if sql.strip().upper() == 'BEGIN IMMEDIATE':
            return self.connection.execute('SELECT pg_advisory_xact_lock(%s)', (_WRITE_LOCK,))
        return self.connection.execute(sql.replace('?', '%s'), parameters)
    def insert_many(self, table, rows, width):
        # One statement per batch, with no psycopg pipeline: compatible with
        # transaction poolers that reject prepared statements and pipelining.
        for start in range(0, len(rows), 100):
            batch = rows[start:start + 100]
            values = ','.join('(' + ','.join(['%s'] * width) + ')' for _ in batch)
            params = tuple(value for row in batch for value in row)
            self.connection.execute(f'INSERT INTO {table} VALUES {values}', params)
    def executescript(self, script):
        for statement in script.split(';'):
            if statement.strip(): self.connection.execute(statement)
    def commit(self): self.connection.commit()
    def close(self): self.connection.close()
    def __enter__(self): return self
    def __exit__(self, exc_type, exc, tb):
        if exc_type is None: self.connection.commit()
        else: self.connection.rollback()
        return False

def postgres_url():
    return os.getenv('DATABASE_URL', '').strip()

def connect():
    url = postgres_url()
    if url:
        import psycopg
        from psycopg.rows import dict_row
        options = {'row_factory':dict_row, 'connect_timeout':10, 'prepare_threshold':None}
        if os.getenv('VERCEL'): options['sslmode'] = 'require'
        return PostgresConnection(psycopg.connect(url, **options))
    if os.getenv('VERCEL'):
        raise RuntimeError('DATABASE_URL is required on Vercel; local SQLite is not durable there')
    db = sqlite3.connect(DB_PATH, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON')
    return db

def initialize():
    if postgres_url():
        return initialize_postgres()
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
        db.executescript(GROUP_SCHEMA)
        db.executescript(CART_BUDGET_SCHEMA)
        db.commit()

def initialize_postgres():
    """Create schema and seed only an empty catalogue, in one locked transaction."""
    with closing(connect()) as db, db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('CREATE SCHEMA IF NOT EXISTS twiggy')
        db.executescript(SCHEMA)
        db.executescript('''
        CREATE TABLE IF NOT EXISTS users (id TEXT PRIMARY KEY, email TEXT UNIQUE, password_hash TEXT, profile TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS sessions (token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE, expires_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS cart_items (user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE, dish_id TEXT NOT NULL REFERENCES dishes(id), quantity INTEGER NOT NULL CHECK(quantity>0 AND quantity<=20), PRIMARY KEY(user_id,dish_id));
        CREATE TABLE IF NOT EXISTS confirmations (id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), snapshot TEXT NOT NULL, expires_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS orders (id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), items_json TEXT NOT NULL, total REAL NOT NULL, created_at TEXT NOT NULL, cancelled INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS genie_chats (user_id TEXT PRIMARY KEY REFERENCES users(id), history TEXT NOT NULL DEFAULT '[]');
        CREATE TABLE IF NOT EXISTS genie_pending (user_id TEXT PRIMARY KEY REFERENCES users(id), confirmation_id TEXT NOT NULL, stage TEXT NOT NULL, high_total INTEGER NOT NULL);
        ''')
        db.executescript(GROUP_SCHEMA)
        db.executescript(CART_BUDGET_SCHEMA)
        if db.execute('SELECT id FROM restaurants LIMIT 1').fetchone(): return
        source = ROOT / 'twiggy_genie_v1'
        restaurants = json.loads((source / 'restaurants.json').read_text(encoding='utf-8'))
        dishes = json.loads((source / 'dishes.json').read_text(encoding='utf-8'))
        db.insert_many('restaurants', [
            (r['id'],r['name'],r['city'],r['cuisine'],r['description'],r['lat'],r['lng'],r['rating'],int(r['is_open']),json.dumps(r,ensure_ascii=False)) for r in restaurants], 10)
        db.insert_many('dishes', [
            (d['id'],d['restaurant_id'],d['name'],d['veg_type'],int(d['jain_friendly']),d['spice_level'],json.dumps(d['allergens'],ensure_ascii=False),d['price'],d['prep_minutes'],d['rating'],json.dumps(d,ensure_ascii=False)) for d in dishes], 11)
