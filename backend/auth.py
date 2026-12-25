import hashlib
import hmac
import json
import secrets
import sqlite3
import psycopg
from contextlib import closing
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Header, HTTPException

from backend.database import connect
from backend.schemas import Credentials, Profile, Signup

router = APIRouter()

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

@router.post('/api/signup', status_code=201)
def signup(body: Signup):
    email = body.email.strip().lower()
    if '@' not in email:
        raise HTTPException(422, 'Invalid email')
    with closing(connect()) as db, db:
        uid = secrets.token_hex(16)
        try:
            db.execute('INSERT INTO users VALUES (?,?,?,?)', (uid, email, hash_password(body.password), body.profile.model_dump_json()))
        except (sqlite3.IntegrityError, psycopg.IntegrityError):
            raise HTTPException(409, 'Account already exists')
        token = issue_token(db, uid)
    return {'token': token}

@router.post('/api/login')
def login(body: Credentials):
    with closing(connect()) as db, db:
        row = db.execute('SELECT * FROM users WHERE email=?', (body.email.strip().lower(),)).fetchone()
        if not row or not verify_password(body.password, row['password_hash']):
            raise HTTPException(401, 'Invalid credentials')
        return {'token': issue_token(db, row['id'])}

@router.post('/api/eval/token')
def eval_token(profile: Profile):
    with closing(connect()) as db, db:
        uid = secrets.token_hex(16)
        db.execute('INSERT INTO users VALUES (?,NULL,NULL,?)', (uid, profile.model_dump_json()))
        return {'token': issue_token(db, uid)}

@router.get('/api/me')
def me(user=Depends(current_user)):
    return user

@router.put('/api/me')
def update_profile(profile: Profile, user=Depends(current_user)):
    with closing(connect()) as db, db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('UPDATE users SET profile=? WHERE id=?', (profile.model_dump_json(), user['id']))
        db.execute('DELETE FROM confirmations WHERE user_id=?', (user['id'],))
    return {'id': user['id'], 'email': user['email'], 'profile': profile}
