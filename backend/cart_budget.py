"""Explicit spending limit for the current cart."""
from contextlib import closing

from fastapi import HTTPException

from backend.database import connect


def current_limit(db, user_id):
    row = db.execute('SELECT max_total FROM cart_budgets WHERE user_id=?', (user_id,)).fetchone()
    return row['max_total'] if row else None


def change_limit(user_id, limit):
    with closing(connect()) as db, db:
        db.execute('BEGIN IMMEDIATE')
        if current_limit(db, user_id) == limit:
            return
        if limit is None:
            clear_limit(db, user_id)
        else:
            db.execute(
                'INSERT INTO cart_budgets VALUES (?,?) ON CONFLICT(user_id) DO UPDATE SET max_total=excluded.max_total',
                (user_id, limit),
            )
        db.execute('DELETE FROM confirmations WHERE user_id=?', (user_id,))


def clear_limit(db, user_id):
    db.execute('DELETE FROM cart_budgets WHERE user_id=?', (user_id,))


def enforce(db, user_id, total, requested_limit=None):
    active_limit = current_limit(db, user_id)
    caps = [limit for limit in (active_limit, requested_limit) if limit is not None]
    if caps and round(total, 2) > min(caps):
        raise HTTPException(422, 'Cart total would exceed the requested budget')
