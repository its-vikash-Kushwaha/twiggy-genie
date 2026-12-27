import json
from contextlib import closing

from fastapi import APIRouter, Depends, HTTPException

from backend import cart_budget
from backend.auth import current_user
from backend.catalog import check_eta_coordinates, eligible, eta
from backend.database import connect
from backend.schemas import CartChange, Quantity, SwapItem

router = APIRouter()

def validate_cart_eta(profile, dish, max_eta):
    if max_eta is not None:
        check_eta_coordinates(profile, max_eta)
        if eta(profile, dish, dish) > max_eta:
            raise HTTPException(422, 'Dish exceeds the requested delivery ETA')

def finish_change(db, user_id, max_total, *, removing=False):
    cart = read_cart(db, user_id)
    if not removing:
        cart_budget.enforce(db, user_id, cart['total'], max_total)
    db.execute('DELETE FROM confirmations WHERE user_id=?', (user_id,))
    return cart

def read_cart(db, user_id):
    rows = db.execute('SELECT c.quantity,d.*,r.name AS restaurant_name FROM cart_items c JOIN dishes d ON d.id=c.dish_id JOIN restaurants r ON r.id=d.restaurant_id WHERE c.user_id=? ORDER BY d.id', (user_id,)).fetchall()
    items = [{'dish_id': d['id'], 'restaurant_id': d['restaurant_id'], 'name': d['name'], 'restaurant': d['restaurant_name'], 'price': d['price'], 'qty': d['quantity']} for d in rows]
    return {'items': items, 'total': sum(x['price'] * x['qty'] for x in items)}

@router.get('/api/cart')
def view_cart(user=Depends(current_user)):
    with closing(connect()) as db: return read_cart(db, user['id'])

@router.post('/api/cart')
def add_to_cart(body: CartChange, user=Depends(current_user)):
    with closing(connect()) as db, db:
        db.execute('BEGIN IMMEDIATE')
        return add_cart_item(db, body, user['id'])


def add_cart_item(db, body, user_id):
    dish = db.execute('SELECT d.*,r.is_open,r.latitude,r.longitude FROM dishes d JOIN restaurants r ON r.id=d.restaurant_id WHERE d.id=? AND r.id=?', (body.dish_id,body.restaurant_id)).fetchone()
    if not dish: raise HTTPException(404, 'Dish not found')
    profile = json.loads(db.execute('SELECT profile FROM users WHERE id=?', (user_id,)).fetchone()['profile'])
    if not dish['is_open'] or not eligible(profile, dish): raise HTTPException(422, 'Dish is unavailable or violates dietary restrictions')
    validate_cart_eta(profile, dish, body.max_eta)
    old = db.execute('SELECT quantity FROM cart_items WHERE user_id=? AND dish_id=?', (user_id, body.dish_id)).fetchone()
    quantity = (old['quantity'] if old else 0) + body.qty
    if quantity > 20: raise HTTPException(422, 'Maximum quantity is 20')
    db.execute('INSERT INTO cart_items VALUES (?,?,?) ON CONFLICT(user_id,dish_id) DO UPDATE SET quantity=excluded.quantity', (user_id,body.dish_id,quantity))
    return finish_change(db, user_id, body.max_total)

@router.put('/api/cart/{dish_id}')
def set_quantity(dish_id: str, body: Quantity, user=Depends(current_user)):
    with closing(connect()) as db, db:
        db.execute('BEGIN IMMEDIATE')
        row = db.execute('SELECT d.*,r.is_open,c.quantity FROM cart_items c JOIN dishes d ON d.id=c.dish_id JOIN restaurants r ON r.id=d.restaurant_id WHERE c.user_id=? AND c.dish_id=?', (user['id'],dish_id)).fetchone()
        if not row: raise HTTPException(404, 'Cart item not found')
        if body.qty == 0: db.execute('DELETE FROM cart_items WHERE user_id=? AND dish_id=?', (user['id'],dish_id))
        else:
            profile = json.loads(db.execute('SELECT profile FROM users WHERE id=?', (user['id'],)).fetchone()['profile'])
            if not row['is_open'] or not eligible(profile,row): raise HTTPException(422, 'Dish is unavailable or violates dietary restrictions')
            db.execute('UPDATE cart_items SET quantity=? WHERE user_id=? AND dish_id=?', (body.qty,user['id'],dish_id))
        return finish_change(db, user['id'], body.max_total, removing=body.qty < row['quantity'])

def swap_cart_item(body: SwapItem, user):
    with closing(connect()) as db:
        db.execute('BEGIN IMMEDIATE')
        with db:
            old = db.execute('SELECT quantity FROM cart_items WHERE user_id=? AND dish_id=?', (user['id'],body.old_dish_id)).fetchone()
            if not old: raise HTTPException(404, 'Original cart item not found')
            if body.old_dish_id == body.dish_id: raise HTTPException(422, 'Choose a different dish')
            dish = db.execute('SELECT d.*,r.is_open,r.latitude,r.longitude FROM dishes d JOIN restaurants r ON r.id=d.restaurant_id WHERE d.id=? AND r.id=?', (body.dish_id,body.restaurant_id)).fetchone()
            if not dish: raise HTTPException(404, 'Replacement dish not found')
            profile = json.loads(db.execute('SELECT profile FROM users WHERE id=?', (user['id'],)).fetchone()['profile'])
            if not dish['is_open'] or not eligible(profile, dish): raise HTTPException(422, 'Replacement violates your restrictions or is unavailable')
            validate_cart_eta(profile, dish, body.max_eta)
            existing = db.execute('SELECT quantity FROM cart_items WHERE user_id=? AND dish_id=?', (user['id'],body.dish_id)).fetchone()
            quantity = old['quantity'] + (existing['quantity'] if existing else 0)
            if quantity > 20: raise HTTPException(422, 'Maximum quantity is 20')
            db.execute('DELETE FROM cart_items WHERE user_id=? AND dish_id=?', (user['id'],body.old_dish_id))
            db.execute('INSERT INTO cart_items VALUES (?,?,?) ON CONFLICT(user_id,dish_id) DO UPDATE SET quantity=excluded.quantity', (user['id'],body.dish_id,quantity))
            return finish_change(db, user['id'], body.max_total)
