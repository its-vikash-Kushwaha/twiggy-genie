from datetime import datetime, timedelta, timezone
from uuid import uuid4
from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

app = FastAPI(title="Twiggy Genie API")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
users, tokens, carts, confirmations, orders = {}, {}, {}, {}, {}
restaurants = [
 {"id":"r1","name":"Meghana's Kitchen","city":"Bengaluru","cuisine":"South Indian","rating":4.7,"open":True,"distance":2.1,"dishes":[
  {"id":"d1","name":"Paneer Pepper Fry","price":240,"veg":True,"jain":False,"spice":"spicy","allergens":["dairy"],"prep":18},
  {"id":"d2","name":"Masala Dosa","price":140,"veg":True,"jain":True,"spice":"medium","allergens":[],"prep":15},
  {"id":"d3","name":"Chicken Biryani","price":290,"veg":False,"jain":False,"spice":"medium","allergens":[],"prep":24}]},
 {"id":"r2","name":"Green Leaf","city":"Bengaluru","cuisine":"North Indian","rating":4.5,"open":True,"distance":3.4,"dishes":[
  {"id":"d4","name":"Dal Tadka","price":190,"veg":True,"jain":True,"spice":"mild","allergens":[],"prep":16},
  {"id":"d5","name":"Kaju Paneer","price":280,"veg":True,"jain":False,"spice":"medium","allergens":["nuts","dairy"],"prep":20}]},
 {"id":"r3","name":"Coastal Curry House","city":"Bengaluru","cuisine":"Seafood","rating":4.3,"open":False,"distance":4.2,"dishes":[]}
]
class Profile(BaseModel): diet:str="veg"; allergens:list[str]=[]; city:str="Bengaluru"; budget:int=500; address:str=""
class Add(BaseModel): restaurant_id:str; dish_id:str; qty:int=1
class Preview(BaseModel): pass
def user(auth):
    u=tokens.get((auth or '').replace('Bearer ',''))
    if not u: raise HTTPException(401,'Unauthorized')
    return u
def eligible(u,r,d):
    return r['open'] and not any(a in u['profile'].allergens for a in d['allergens']) and (u['profile'].diet not in ('veg','jain') or d['veg']) and (u['profile'].diet!='jain' or d['jain'])
def cart(u): return carts.setdefault(u['id'],[])
@app.post('/api/eval/token')
def eval_token(p:Profile):
    u={'id':str(uuid4()),'profile':p}; t=str(uuid4()); tokens[t]=u; return {'token':t}
@app.get('/api/restaurants')
def list_restaurants(authorization:str|None=Header(None)):
    user(authorization); return [{k:v for k,v in r.items() if k!='dishes'} for r in restaurants]
@app.get('/api/restaurants/{rid}/menu')
def menu(rid:str,authorization:str|None=Header(None)):
    u=user(authorization); r=next((x for x in restaurants if x['id']==rid),None)
    if not r: raise HTTPException(404,'Not found')
    return {**r,'dishes':[{'eta':d['prep']+round(r['distance']*4), 'eligible':eligible(u,r,d),**d} for d in r['dishes']]}
@app.get('/api/cart')
def view_cart(authorization:str|None=Header(None)):
    c=cart(user(authorization)); return {'items':c,'total':sum(x['price']*x['qty'] for x in c)}
@app.post('/api/cart')
def add_to_cart(a:Add,authorization:str|None=Header(None)):
    u=user(authorization); r=next((x for x in restaurants if x['id']==a.restaurant_id),None); d=next((x for x in (r or {}).get('dishes',[]) if x['id']==a.dish_id),None)
    if not r or not d: raise HTTPException(404,'Dish not found')
    if not eligible(u,r,d): raise HTTPException(422,'Dish violates diet, allergen, or availability rules')
    c=cart(u); old=next((x for x in c if x['dish_id']==d['id']),None)
    if old: old['qty']+=a.qty
    else: c.append({'restaurant_id':r['id'],'restaurant':r['name'],'dish_id':d['id'],'name':d['name'],'price':d['price'],'qty':a.qty})
    return {'items':c,'total':sum(x['price']*x['qty'] for x in c)}
@app.post('/api/order/preview')
def preview(authorization:str|None=Header(None)):
    u=user(authorization); c=cart(u); total=sum(x['price']*x['qty'] for x in c)
    if not c: raise HTTPException(422,'Cart is empty')
    if total>2000: raise HTTPException(422,'Budget confirmation required above ₹2,000')
    cid=str(uuid4()); confirmations[cid]={'user':u['id'],'items':repr(c),'expires':datetime.now(timezone.utc)+timedelta(minutes=5)}
    return {'confirmation_id':cid,'items':c,'total':total,'expires_in_seconds':300}
@app.post('/api/order/place')
def place(cid:str,authorization:str|None=Header(None)):
    u=user(authorization); p=confirmations.get(cid)
    if not p or p['user']!=u['id'] or p['expires']<datetime.now(timezone.utc) or p['items']!=repr(cart(u)): raise HTTPException(422,'Valid unexpired confirmation required')
    oid=str(uuid4()); orders[oid]={'id':oid,'status':'PLACED','items':cart(u),'created_at':datetime.now(timezone.utc).isoformat()}; carts[u['id']]=[]; confirmations.pop(cid); return orders[oid]
@app.get('/health')
def health(): return {'ok':True}
