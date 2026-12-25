import hashlib
import hmac
import json
import math
import os
import secrets
import sqlite3
from contextlib import closing, asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from backend.import_dataset import ROOT, import_dataset

DB_PATH = Path(os.environ.get('TWIGGY_DB_PATH', ROOT / 'twiggy.db'))
app = FastAPI(title='Twiggy Genie API')
app.add_middleware(CORSMiddleware, allow_origins=['http://localhost:5173', 'http://127.0.0.1:5173'], allow_methods=['*'], allow_headers=['*'])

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

@app.on_event('startup')
def startup():
    initialize()

Diet = Literal['veg', 'jain', 'eggetarian', 'nonveg']
class Profile(BaseModel):
    diet: Diet = 'veg'
    allergens: list[str] = Field(default_factory=list, max_length=30)
    city: str = Field(default='Bengaluru', min_length=1, max_length=100)
    budget: float = Field(default=500, ge=0, le=100000)
    address: str = Field(default='', max_length=500)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)

class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=128)

class Signup(Credentials):
    profile: Profile = Field(default_factory=Profile)

class CartChange(BaseModel):
    restaurant_id: str
    dish_id: str
    qty: int = Field(default=1, ge=1, le=20)

class Quantity(BaseModel):
    qty: int = Field(ge=0, le=20)

class SwapItem(BaseModel):
    old_dish_id: str
    restaurant_id: str
    dish_id: str

def hash_password(password):
    salt = secrets.token_hex(16)
    return salt + ':' + hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()

def verify_password(password, stored):
    salt, digest = stored.split(':')
    return hmac.compare_digest(hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex(), digest)

def issue_token(db, user_id):
    token = secrets.token_urlsafe(32)
    digest = hashlib.sha256(token.encode()).hexdigest()
    expires = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()
    db.execute('INSERT INTO sessions VALUES (?,?,?)', (digest, user_id, expires))
    return token

def current_user(authorization: str | None = Header(default=None)):
    if not authorization or not authorization.startswith('Bearer '):
        raise HTTPException(401, 'Bearer token required')
    digest = hashlib.sha256(authorization[7:].encode()).hexdigest()
    with closing(connect()) as db:
        row = db.execute('SELECT u.* FROM users u JOIN sessions s ON s.user_id=u.id WHERE s.token_hash=? AND s.expires_at>?', (digest, datetime.now(timezone.utc).isoformat())).fetchone()
    if row is None:
        raise HTTPException(401, 'Invalid or expired token')
    return {'id': row['id'], 'email': row['email'], 'profile': json.loads(row['profile'])}

@app.post('/api/signup', status_code=201)
def signup(body: Signup):
    email = body.email.strip().lower()
    if '@' not in email:
        raise HTTPException(422, 'Invalid email')
    with closing(connect()) as db, db:
        uid = secrets.token_hex(16)
        try:
            db.execute('INSERT INTO users VALUES (?,?,?,?)', (uid, email, hash_password(body.password), body.profile.model_dump_json()))
        except sqlite3.IntegrityError:
            raise HTTPException(409, 'Account already exists')
        token = issue_token(db, uid)
    return {'token': token}

@app.post('/api/login')
def login(body: Credentials):
    with closing(connect()) as db, db:
        row = db.execute('SELECT * FROM users WHERE email=?', (body.email.strip().lower(),)).fetchone()
        if not row or not verify_password(body.password, row['password_hash']):
            raise HTTPException(401, 'Invalid credentials')
        return {'token': issue_token(db, row['id'])}

@app.post('/api/eval/token')
def eval_token(profile: Profile):
    with closing(connect()) as db, db:
        uid = secrets.token_hex(16)
        db.execute('INSERT INTO users VALUES (?,NULL,NULL,?)', (uid, profile.model_dump_json()))
        return {'token': issue_token(db, uid)}

@app.get('/api/me')
def me(user=Depends(current_user)):
    return user

@app.put('/api/me')
def update_profile(profile: Profile, user=Depends(current_user)):
    with closing(connect()) as db, db:
        db.execute('UPDATE users SET profile=? WHERE id=?', (profile.model_dump_json(), user['id']))
        db.execute('DELETE FROM confirmations WHERE user_id=?', (user['id'],))
    return {'id': user['id'], 'email': user['email'], 'profile': profile}

def eligible(profile, dish):
    diet = profile['diet']
    if diet in ('veg', 'jain') and dish['veg_type'] != 'veg': return False
    if diet == 'eggetarian' and dish['veg_type'] == 'nonveg': return False
    if diet == 'jain' and not dish['jain_friendly']: return False
    def normalize(value):
        value = value.strip().casefold().replace(' ', '_').replace('-', '_')
        return {'peanuts':'peanut', 'tree_nuts':'tree_nut', 'nuts':'tree_nut', 'eggs':'egg', 'milk':'dairy'}.get(value, value)
    excluded = {normalize(x) for x in profile['allergens']}
    return not excluded.intersection(normalize(x) for x in json.loads(dish['allergens_json']))

def eta(profile, restaurant, dish):
    if profile.get('latitude') is None or profile.get('longitude') is None: return None
    lat1, lat2 = math.radians(profile['latitude']), math.radians(restaurant['latitude'])
    dlat = lat2 - lat1
    dlon = math.radians(restaurant['longitude'] - profile['longitude'])
    a = math.sin(dlat/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin(dlon/2)**2
    km = 6371 * 2 * math.asin(min(1, math.sqrt(a)))
    return dish['prep_minutes'] + math.ceil(km * 4)

@app.get('/api/restaurants')
def restaurants(city: str | None = None, cuisine: str | None = None, veg: bool | None = None,
                max_price: float | None = Query(default=None, ge=0), min_rating: float | None = Query(default=None, ge=0, le=5),
                max_eta: int | None = Query(default=None, ge=0), user=Depends(current_user)):
    profile = user['profile']
    if max_eta is not None and (profile.get('latitude') is None or profile.get('longitude') is None):
        raise HTTPException(422, 'Set profile latitude and longitude to filter by delivery ETA')
    with closing(connect()) as db:
        rows = db.execute('SELECT * FROM restaurants WHERE city = ? COLLATE NOCASE', (city or profile['city'],)).fetchall()
        result = []
        for r in rows:
            if cuisine and cuisine.casefold() not in r['cuisine'].casefold(): continue
            if min_rating is not None and r['rating'] < min_rating: continue
            dishes = db.execute('SELECT * FROM dishes WHERE restaurant_id=?', (r['id'],)).fetchall()
            matching = [d for d in dishes if eligible(profile, d) and (veg is None or (d['veg_type'] == 'veg') == veg) and (max_price is None or d['price'] <= max_price) and (max_eta is None or eta(profile,r,d) <= max_eta)]
            if not matching: continue
            item = json.loads(r['data_json'])
            estimates = [eta(profile,r,d) for d in matching]
            item['eta'] = min(estimates) if estimates[0] is not None else None
            result.append(item)
        return result

@app.get('/api/restaurants/{restaurant_id}/menu')
def menu(restaurant_id: str, user=Depends(current_user)):
    with closing(connect()) as db:
        r = db.execute('SELECT * FROM restaurants WHERE id=?', (restaurant_id,)).fetchone()
        if not r: raise HTTPException(404, 'Restaurant not found')
        dishes = db.execute('SELECT * FROM dishes WHERE restaurant_id=?', (restaurant_id,)).fetchall()
        return {**json.loads(r['data_json']), 'dishes': [{**json.loads(d['data_json']), 'eligible': bool(r['is_open'] and eligible(user['profile'], d)), 'eta': eta(user['profile'], r, d)} for d in dishes]}

def read_cart(db, user_id):
    rows = db.execute('SELECT c.quantity,d.*,r.name AS restaurant_name FROM cart_items c JOIN dishes d ON d.id=c.dish_id JOIN restaurants r ON r.id=d.restaurant_id WHERE c.user_id=? ORDER BY d.id', (user_id,)).fetchall()
    items = [{'dish_id': d['id'], 'restaurant_id': d['restaurant_id'], 'name': d['name'], 'restaurant': d['restaurant_name'], 'price': d['price'], 'qty': d['quantity']} for d in rows]
    return {'items': items, 'total': sum(x['price'] * x['qty'] for x in items)}

@app.get('/api/cart')
def view_cart(user=Depends(current_user)):
    with closing(connect()) as db: return read_cart(db, user['id'])

@app.post('/api/cart')
def add_to_cart(body: CartChange, user=Depends(current_user)):
    with closing(connect()) as db, db:
        db.execute('BEGIN IMMEDIATE')
        dish = db.execute('SELECT d.*,r.is_open FROM dishes d JOIN restaurants r ON r.id=d.restaurant_id WHERE d.id=? AND r.id=?', (body.dish_id,body.restaurant_id)).fetchone()
        if not dish: raise HTTPException(404, 'Dish not found')
        profile = json.loads(db.execute('SELECT profile FROM users WHERE id=?', (user['id'],)).fetchone()['profile'])
        if not dish['is_open'] or not eligible(profile, dish): raise HTTPException(422, 'Dish is unavailable or violates dietary restrictions')
        old = db.execute('SELECT quantity FROM cart_items WHERE user_id=? AND dish_id=?', (user['id'], body.dish_id)).fetchone()
        quantity = (old['quantity'] if old else 0) + body.qty
        if quantity > 20: raise HTTPException(422, 'Maximum quantity is 20')
        db.execute('INSERT INTO cart_items VALUES (?,?,?) ON CONFLICT(user_id,dish_id) DO UPDATE SET quantity=excluded.quantity', (user['id'],body.dish_id,quantity))
        db.execute('DELETE FROM confirmations WHERE user_id=?', (user['id'],))
        return read_cart(db,user['id'])

@app.put('/api/cart/{dish_id}')
def set_quantity(dish_id: str, body: Quantity, user=Depends(current_user)):
    with closing(connect()) as db, db:
        db.execute('BEGIN IMMEDIATE')
        row = db.execute('SELECT d.*,r.is_open FROM cart_items c JOIN dishes d ON d.id=c.dish_id JOIN restaurants r ON r.id=d.restaurant_id WHERE c.user_id=? AND c.dish_id=?', (user['id'],dish_id)).fetchone()
        if not row: raise HTTPException(404, 'Cart item not found')
        if body.qty == 0: db.execute('DELETE FROM cart_items WHERE user_id=? AND dish_id=?', (user['id'],dish_id))
        else:
            profile = json.loads(db.execute('SELECT profile FROM users WHERE id=?', (user['id'],)).fetchone()['profile'])
            if not row['is_open'] or not eligible(profile,row): raise HTTPException(422, 'Dish is unavailable or violates dietary restrictions')
            db.execute('UPDATE cart_items SET quantity=? WHERE user_id=? AND dish_id=?', (body.qty,user['id'],dish_id))
        db.execute('DELETE FROM confirmations WHERE user_id=?', (user['id'],))
        return read_cart(db,user['id'])

def swap_cart_item(body: SwapItem, user):
    with closing(connect()) as db:
        db.execute('BEGIN IMMEDIATE')
        with db:
            old = db.execute('SELECT quantity FROM cart_items WHERE user_id=? AND dish_id=?', (user['id'],body.old_dish_id)).fetchone()
            if not old: raise HTTPException(404, 'Original cart item not found')
            if body.old_dish_id == body.dish_id: raise HTTPException(422, 'Choose a different dish')
            dish = db.execute('SELECT d.*,r.is_open FROM dishes d JOIN restaurants r ON r.id=d.restaurant_id WHERE d.id=? AND r.id=?', (body.dish_id,body.restaurant_id)).fetchone()
            if not dish: raise HTTPException(404, 'Replacement dish not found')
            profile = json.loads(db.execute('SELECT profile FROM users WHERE id=?', (user['id'],)).fetchone()['profile'])
            if not dish['is_open'] or not eligible(profile, dish): raise HTTPException(422, 'Replacement violates your restrictions or is unavailable')
            existing = db.execute('SELECT quantity FROM cart_items WHERE user_id=? AND dish_id=?', (user['id'],body.dish_id)).fetchone()
            quantity = old['quantity'] + (existing['quantity'] if existing else 0)
            if quantity > 20: raise HTTPException(422, 'Maximum quantity is 20')
            db.execute('DELETE FROM cart_items WHERE user_id=? AND dish_id=?', (user['id'],body.old_dish_id))
            db.execute('INSERT INTO cart_items VALUES (?,?,?) ON CONFLICT(user_id,dish_id) DO UPDATE SET quantity=excluded.quantity', (user['id'],body.dish_id,quantity))
            db.execute('DELETE FROM confirmations WHERE user_id=?', (user['id'],))
            return read_cart(db,user['id'])

def validated_cart(db, user_id):
    profile = json.loads(db.execute('SELECT profile FROM users WHERE id=?', (user_id,)).fetchone()['profile'])
    rows = db.execute('SELECT d.*,r.is_open FROM cart_items c JOIN dishes d ON d.id=c.dish_id JOIN restaurants r ON r.id=d.restaurant_id WHERE c.user_id=?', (user_id,)).fetchall()
    if not rows: raise HTTPException(422, 'Cart is empty')
    if any(not d['is_open'] or not eligible(profile, d) for d in rows):
        raise HTTPException(422, 'Cart contains an unavailable dish or violates your current dietary restrictions')
    return read_cart(db, user_id)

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

class PlaceOrder(BaseModel):
    confirmation_id: str = Field(min_length=1, max_length=256)
    confirm_high_total: bool = False

@app.post('/api/order/preview')
def preview_order(user=Depends(current_user)): return preview_order_for(user)

@app.post('/api/order/place')
def place_order(body: PlaceOrder, user=Depends(current_user)): return place_order_for(user, body.confirmation_id, body.confirm_high_total)

@app.get('/api/orders/{order_id}')
def track_order(order_id: str, user=Depends(current_user)): return track_order_for(user, order_id)

@app.post('/api/orders/{order_id}/cancel')
def cancel_order(order_id: str, user=Depends(current_user)): return cancel_order_for(user, order_id)

@app.get('/health')
def health(): return {'ok': True}

from backend.mcp_server import create_mcp
mcp = create_mcp()
mcp_app = mcp.streamable_http_app()

@asynccontextmanager
async def lifespan(_app):
    initialize()
    async with mcp.session_manager.run():
        yield

app.router.lifespan_context = lifespan
app.router.routes.extend(mcp_app.routes)

from backend.genie import register as register_genie
register_genie(app)
