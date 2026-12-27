"""Server-owned dish choices for the human-in-the-loop chat."""
import json
import secrets
from contextlib import closing
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from pydantic import BaseModel, Field

from backend import carts, database
from backend.genie_grounding import label
from backend.schemas import CartChange


class DishSelection(BaseModel):
    selection_id: str = Field(min_length=1, max_length=64)
    dish_id: str = Field(min_length=1, max_length=64)


def clear(user_id):
    with closing(database.connect()) as db, db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('DELETE FROM genie_choices WHERE user_id=?', (user_id,))


def offer(user_id, dishes, *, quantity=1, max_total=None, max_eta=None):
    selection_id = secrets.token_urlsafe(18)
    with closing(database.connect()) as db, db:
        db.execute('BEGIN IMMEDIATE')
        total = carts.read_cart(db, user_id)['total']
        options = {}
        for dish in dishes:
            if max_total is not None and round(total + dish['price'] * quantity, 2) > max_total:
                continue
            if max_eta is not None and (dish['eta'] is None or dish['eta'] > max_eta):
                continue
            options.setdefault(dish['id'], {
                'id': dish['id'], 'restaurant_id': dish['restaurant_id'],
                'name': label(dish['name']), 'restaurant': label(dish['restaurant']),
                'price': dish['price'], 'quantity': quantity, 'allergens': dish['allergens'],
                'spice_level': dish['spice_level'], 'eta': dish['eta'],
            })
            if len(options) == 3:
                break
        if not options:
            return None
        expires_at = (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat()
        payload = json.dumps({'options': options, 'max_total': max_total, 'max_eta': max_eta})
        db.execute(
            'INSERT INTO genie_choices (user_id,id,payload,expires_at) VALUES (?,?,?,?) '
            'ON CONFLICT(user_id) DO UPDATE SET id=excluded.id,payload=excluded.payload,expires_at=excluded.expires_at',
            (user_id, selection_id, payload, expires_at),
        )
    return {'selection_id': selection_id, 'options': list(options.values())}


def select(user_id, selection):
    with closing(database.connect()) as db, db:
        db.execute('BEGIN IMMEDIATE')
        pending = db.execute('SELECT * FROM genie_choices WHERE user_id=? AND id=?',
                             (user_id, selection.selection_id)).fetchone()
        if not pending or pending['expires_at'] <= datetime.now(timezone.utc).isoformat():
            raise HTTPException(409, 'These choices have expired or were already used. Ask Genie for fresh options.')
        payload = json.loads(pending['payload'])
        option = payload['options'].get(selection.dish_id)
        if not option:
            raise HTTPException(422, 'Choose a dish from the options shown.')
        dish = db.execute(
            'SELECT d.price,d.allergens_json,r.city FROM dishes d JOIN restaurants r ON r.id=d.restaurant_id '
            'WHERE d.id=? AND r.id=?', (option['id'], option['restaurant_id']),
        ).fetchone()
        profile = json.loads(db.execute('SELECT profile FROM users WHERE id=?', (user_id,)).fetchone()['profile'])
        if (not dish or dish['price'] != option['price']
                or json.loads(dish['allergens_json']) != option['allergens']
                or dish['city'].casefold() != profile['city'].casefold()):
            raise HTTPException(409, 'This dish has changed. Ask Genie for fresh options.')
        cart = carts.add_cart_item(db, CartChange(
            restaurant_id=option['restaurant_id'], dish_id=option['id'], qty=option['quantity'],
            max_total=payload['max_total'], max_eta=payload['max_eta'],
        ), user_id)
        db.execute('DELETE FROM genie_choices WHERE user_id=?', (user_id,))
        return cart
