import json
import secrets
from contextlib import closing
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException

from backend import cart_budget
from backend.auth import current_user
from backend.carts import read_cart
from backend.catalog import eligible
from backend.database import connect
from backend.schemas import PlaceOrder

router = APIRouter()

def validated_cart(db, user_id):
    profile = json.loads(db.execute('SELECT profile FROM users WHERE id=?', (user_id,)).fetchone()['profile'])
    rows = db.execute('SELECT d.*,r.is_open FROM cart_items c JOIN dishes d ON d.id=c.dish_id JOIN restaurants r ON r.id=d.restaurant_id WHERE c.user_id=?', (user_id,)).fetchall()
    if not rows: raise HTTPException(422, 'Cart is empty')
    if any(not d['is_open'] or not eligible(profile, d) for d in rows):
        raise HTTPException(422, 'Cart contains an unavailable dish or violates your current dietary restrictions')
    cart = read_cart(db, user_id)
    cart_budget.enforce(db, user_id, cart['total'])
    return cart

def cart_snapshot(cart):
    return json.dumps(cart, sort_keys=True, separators=(',', ':'))

def preview_order_for(user):
    with closing(connect()) as db:
        db.execute('BEGIN IMMEDIATE')
        with db:
            cart = validated_cart(db, user['id'])
            confirmation_id = secrets.token_urlsafe(32)
            expires = (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat()
            db.execute('DELETE FROM confirmations WHERE user_id=?', (user['id'],))
            db.execute('INSERT INTO confirmations VALUES (?,?,?,?)', (confirmation_id, user['id'], cart_snapshot(cart), expires))
            return {**cart, 'confirmation_id':confirmation_id, 'expires_at':expires, 'requires_high_total_confirmation':cart['total'] > 2000}

def place_order_for(user, confirmation_id, confirm_high_total=False):
    with closing(connect()) as db:
        db.execute('BEGIN IMMEDIATE')
        with db:
            confirmation = db.execute('SELECT * FROM confirmations WHERE id=? AND user_id=?', (confirmation_id, user['id'])).fetchone()
            if not confirmation or confirmation['expires_at'] <= datetime.now(timezone.utc).isoformat():
                raise HTTPException(422, 'Valid unexpired confirmation required')
            cart = validated_cart(db, user['id'])
            if confirmation['snapshot'] != cart_snapshot(cart): raise HTTPException(422, 'Cart changed; preview again')
            if cart['total'] > 2000 and not confirm_high_total: raise HTTPException(422, 'Explicit additional confirmation required above 2000')
            oid = secrets.token_urlsafe(18)
            now = datetime.now(timezone.utc).isoformat()
            db.execute('INSERT INTO orders VALUES (?,?,?,?,?,0)', (oid, user['id'], json.dumps(cart['items']), cart['total'], now))
            db.execute('DELETE FROM cart_items WHERE user_id=?', (user['id'],))
            db.execute('DELETE FROM confirmations WHERE user_id=?', (user['id'],))
            cart_budget.clear_limit(db, user['id'])
            return {'order_id':oid, 'status':'PLACED', 'items':cart['items'], 'total':cart['total'], 'created_at':now}

def order_status(row):
    if row['cancelled']: return 'CANCELLED'
    age = (datetime.now(timezone.utc) - datetime.fromisoformat(row['created_at'])).total_seconds()
    return ['PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED'][min(4, max(0, int(age // 30)))]

def track_order_for(user, order_id):
    with closing(connect()) as db:
        row = db.execute('SELECT * FROM orders WHERE id=? AND user_id=?', (order_id, user['id'])).fetchone()
        if not row: raise HTTPException(404, 'Order not found')
        return {'order_id':row['id'], 'status':order_status(row), 'items':json.loads(row['items_json']), 'total':row['total'], 'created_at':row['created_at']}

def cancel_order_for(user, order_id):
    with closing(connect()) as db:
        db.execute('BEGIN IMMEDIATE')
        with db:
            row = db.execute('SELECT * FROM orders WHERE id=? AND user_id=?', (order_id, user['id'])).fetchone()
            if not row: raise HTTPException(404, 'Order not found')
            if order_status(row) not in ('PLACED', 'ACCEPTED'): raise HTTPException(422, 'Order cannot be cancelled at this stage')
            db.execute('UPDATE orders SET cancelled=1 WHERE id=? AND user_id=?', (order_id, user['id']))
            return {'order_id':order_id, 'status':'CANCELLED'}
@router.post('/api/order/preview')
def preview_order(user=Depends(current_user)): return preview_order_for(user)

@router.post('/api/order/place')
def place_order(body: PlaceOrder, user=Depends(current_user)): return place_order_for(user, body.confirmation_id, body.confirm_high_total)

@router.get('/api/orders/{order_id}')
def track_order(order_id: str, user=Depends(current_user)): return track_order_for(user, order_id)

@router.post('/api/orders/{order_id}/cancel')
def cancel_order(order_id: str, user=Depends(current_user)): return cancel_order_for(user, order_id)
