"""Versioned, additive commerce schema upgrades shared by both databases."""

MIGRATIONS = (
    (1, """
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY, email TEXT UNIQUE, password_hash TEXT,
    profile TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS cart_items (
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    dish_id TEXT NOT NULL REFERENCES dishes(id),
    quantity INTEGER NOT NULL CHECK(quantity > 0 AND quantity <= 20),
    PRIMARY KEY(user_id, dish_id)
);
CREATE TABLE IF NOT EXISTS confirmations (
    id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id),
    snapshot TEXT NOT NULL, expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS orders (
    id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id),
    items_json TEXT NOT NULL, total REAL NOT NULL, created_at TEXT NOT NULL,
    cancelled INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS genie_chats (
    user_id TEXT PRIMARY KEY REFERENCES users(id),
    history TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS genie_pending (
    user_id TEXT PRIMARY KEY REFERENCES users(id),
    confirmation_id TEXT NOT NULL, stage TEXT NOT NULL, high_total INTEGER NOT NULL
);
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
CREATE TABLE IF NOT EXISTS cart_budgets (
    user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    max_total REAL NOT NULL CHECK(max_total >= 0)
);
    """),
    (2, """
CREATE INDEX IF NOT EXISTS idx_confirmations_user ON confirmations(user_id);
CREATE INDEX IF NOT EXISTS idx_group_orders_owner ON group_orders(owner_id);
CREATE INDEX IF NOT EXISTS idx_group_orders_expiry ON group_orders(expires_at);
    """),
    (3, """
CREATE TABLE IF NOT EXISTS genie_choices (
    user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    id TEXT NOT NULL,
    payload TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
    """),
)


def apply_migrations(db):
    """Apply and record upgrades inside the caller's write transaction."""
    db.execute('CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY)')
    applied = {row['version'] for row in db.execute('SELECT version FROM schema_migrations')}
    for version, script in MIGRATIONS:
        if version in applied:
            continue
        for statement in script.strip().rstrip(';').split(';'):
            db.execute(statement)
        db.execute('INSERT INTO schema_migrations (version) VALUES (?)', (version,))
