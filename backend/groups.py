from contextlib import closing
from datetime import datetime, timedelta, timezone
import hashlib
import json
import secrets

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from backend.auth import current_user
from backend.carts import finish_change
from backend.catalog import eligible
from backend.database import connect

router = APIRouter(prefix='/api/groups')


class CreateGroup(BaseModel):
    restaurant_id: str = Field(min_length=1, max_length=40)

class GroupQuantity(BaseModel):
    qty: int = Field(ge=0, le=20)


def group_key(code):
    return hashlib.sha256(code.encode()).hexdigest()


def now():
    return datetime.now(timezone.utc)


def profile_for(db, user_id):
    return json.loads(db.execute('SELECT profile FROM users WHERE id=?', (user_id,)).fetchone()['profile'])


def find_group(db, code):
    group = db.execute(
        'SELECT g.*,r.name,r.city,r.is_open FROM group_orders g JOIN restaurants r ON r.id=g.restaurant_id '
        'WHERE g.id=? AND g.expires_at>?',
        (group_key(code), now().isoformat()),
    ).fetchone()
    if not group:
        raise HTTPException(404, 'Group link has expired or was closed')
    return group


def view(db, group, user_id):
    rows = db.execute(
        'SELECT i.user_id,i.dish_id,i.quantity,d.name,d.price FROM group_items i '
        'JOIN dishes d ON d.id=i.dish_id WHERE i.group_id=? ORDER BY i.dish_id,i.user_id',
        (group['id'],),
    ).fetchall()
    items = [dict(dish_id=row['dish_id'], name=row['name'], price=row['price'],
                  qty=row['quantity'], mine=row['user_id'] == user_id) for row in rows]
    return {
        'restaurant_id': group['restaurant_id'], 'restaurant': group['name'], 'is_host': group['owner_id'] == user_id,
        'expires_at': group['expires_at'], 'items': items, 'total': sum(item['price'] * item['qty'] for item in items),
    }


@router.post('', status_code=201)
def create_group(body: CreateGroup, user=Depends(current_user)):
    code = secrets.token_urlsafe(24)
    with closing(connect()) as db, db:
        db.execute('BEGIN IMMEDIATE')
        restaurant = db.execute('SELECT * FROM restaurants WHERE id=?', (body.restaurant_id,)).fetchone()
        if not restaurant or not restaurant['is_open'] or restaurant['city'].casefold() != profile_for(db, user['id'])['city'].casefold():
            raise HTTPException(422, 'Choose an open restaurant in your city')
        db.execute('DELETE FROM group_orders WHERE expires_at<=?', (now().isoformat(),))
        active = db.execute('SELECT COUNT(*) AS n FROM group_orders WHERE owner_id=?', (user['id'],)).fetchone()['n']
        if active >= 3:
            raise HTTPException(409, 'Close an existing group before making another')
        db.execute('INSERT INTO group_orders VALUES (?,?,?,?)', (
            group_key(code), user['id'], body.restaurant_id, (now() + timedelta(hours=2)).isoformat(),
        ))
        return {'code': code, **view(db, find_group(db, code), user['id'])}


@router.get('/{code}')
def get_group(code: str, user=Depends(current_user)):
    with closing(connect()) as db:
        return view(db, find_group(db, code), user['id'])


@router.put('/{code}/items/{dish_id}')
def set_group_item(code: str, dish_id: str, body: GroupQuantity, user=Depends(current_user)):
    with closing(connect()) as db, db:
        db.execute('BEGIN IMMEDIATE')
        group = find_group(db, code)
        keys = (group['id'], user['id'], dish_id)
        if body.qty == 0:
            db.execute('DELETE FROM group_items WHERE group_id=? AND user_id=? AND dish_id=?', keys)
        else:
            dish = db.execute('SELECT * FROM dishes WHERE id=? AND restaurant_id=?', (dish_id, group['restaurant_id'])).fetchone()
            if not dish or not group['is_open'] or not eligible(profile_for(db, user['id']), dish):
                raise HTTPException(422, 'Dish is unavailable or violates your dietary restrictions')
            others = db.execute(
                'SELECT COALESCE(SUM(quantity),0) AS n FROM group_items WHERE group_id=? AND dish_id=? AND user_id<>?',
                (group['id'], dish_id, user['id']),
            ).fetchone()['n']
            if others + body.qty > 20:
                raise HTTPException(422, 'The group can select at most 20 of this dish')
            db.execute(
                'INSERT INTO group_items VALUES (?,?,?,?) ON CONFLICT(group_id,user_id,dish_id) '
                'DO UPDATE SET quantity=excluded.quantity',
                (*keys, body.qty),
            )
        return view(db, group, user['id'])


def require_host(group, user_id):
    if group['owner_id'] != user_id:
        raise HTTPException(403, 'Only the host can manage group checkout')


@router.post('/{code}/transfer')
def transfer_group(code: str, user=Depends(current_user)):
    with closing(connect()) as db, db:
        db.execute('BEGIN IMMEDIATE')
        group = find_group(db, code)
        require_host(group, user['id'])
        if not group['is_open']:
            raise HTTPException(422, 'The group restaurant is closed')
        rows = db.execute(
            'SELECT i.user_id,i.quantity,d.* FROM group_items i JOIN dishes d ON d.id=i.dish_id WHERE i.group_id=?',
            (group['id'],),
        ).fetchall()
        if not rows:
            raise HTTPException(422, 'Add at least one dish before transferring the group')
        host = profile_for(db, user['id'])
        if group['city'].casefold() != host['city'].casefold():
            raise HTTPException(422, 'The restaurant no longer matches the host’s city')
        quantities = {}
        for row in rows:
            if not eligible(host, row) or not eligible(profile_for(db, row['user_id']), row):
                raise HTTPException(422, 'A selection conflicts with a saved diet or allergen. Remove it from the group before checkout.')
            quantities[row['id']] = quantities.get(row['id'], 0) + row['quantity']
        for dish_id, quantity in quantities.items():
            prior = db.execute('SELECT quantity FROM cart_items WHERE user_id=? AND dish_id=?', (user['id'], dish_id)).fetchone()
            quantity += prior['quantity'] if prior else 0
            if quantity > 20:
                raise HTTPException(422, 'A dish would exceed the cart quantity limit')
            db.execute(
                'INSERT INTO cart_items VALUES (?,?,?) ON CONFLICT(user_id,dish_id) DO UPDATE SET quantity=excluded.quantity',
                (user['id'], dish_id, quantity),
            )
        db.execute('DELETE FROM group_orders WHERE id=?', (group['id'],))
        return finish_change(db, user['id'], None)


@router.delete('/{code}')
def close_group(code: str, user=Depends(current_user)):
    with closing(connect()) as db, db:
        db.execute('BEGIN IMMEDIATE')
        group = find_group(db, code)
        require_host(group, user['id'])
        db.execute('DELETE FROM group_orders WHERE id=?', (group['id'],))
        return {'closed': True}
