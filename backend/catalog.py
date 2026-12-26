import json
import math
from contextlib import closing

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.auth import current_user
from backend.database import connect
from backend.food_categories import matches_category

router = APIRouter()

def eligible(profile, dish):
    diet = profile['diet']
    if diet in ('veg', 'jain') and dish['veg_type'] != 'veg': return False
    if diet == 'eggetarian' and dish['veg_type'] == 'nonveg': return False
    if diet == 'jain' and not dish['jain_friendly']: return False
    def normalize(value):
        value = value.strip().casefold().replace(' ', '_').replace('-', '_')
        return {'peanuts':'peanut', 'tree_nuts':'tree_nut', 'nuts':'tree_nut', 'eggs':'egg',
                'milk':'dairy', 'soya':'soy'}.get(value, value)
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


def check_eta_coordinates(profile, max_eta):
    if max_eta is not None and (profile.get('latitude') is None or profile.get('longitude') is None):
        raise HTTPException(422, 'Set profile latitude and longitude to filter by delivery ETA')


def find_dishes(profile, *, name_terms, category, restaurant_name, max_price, veg_only, jain_only, exclude_allergens, max_eta=None):
    """Search full open menus in the saved city, with profile eligibility."""
    check_eta_coordinates(profile, max_eta)
    profile = {**profile, 'allergens': [*profile['allergens'], *exclude_allergens]}
    terms = [term.strip().casefold() for term in name_terms if term.strip()]
    found = []
    with closing(connect()) as db:
        rows = db.execute(
            'SELECT d.*, r.name AS restaurant, r.cuisine, r.latitude, r.longitude '
            'FROM dishes d JOIN restaurants r ON r.id=d.restaurant_id '
            'WHERE LOWER(r.city)=LOWER(?) AND r.is_open=1 ORDER BY d.rating DESC, d.price, d.id',
            (profile['city'],),
        )
        for row in rows:
            name = row['name']
            if restaurant_name and row['restaurant'].casefold() != restaurant_name.strip().casefold():
                continue
            if not all(term in name.casefold() for term in terms) or not matches_category(category, name, row['cuisine']):
                continue
            if (max_price is not None and row['price'] > max_price) or (veg_only and row['veg_type'] != 'veg'):
                continue
            if (jain_only and not row['jain_friendly']) or not eligible(profile, row):
                continue
            estimate = eta(profile, row, row)
            if max_eta is not None and estimate > max_eta:
                continue
            found.append({
                'id': row['id'], 'restaurant_id': row['restaurant_id'], 'name': name,
                'restaurant': row['restaurant'], 'cuisine': row['cuisine'], 'price': row['price'],
                'allergens': json.loads(row['allergens_json']), 'spice_level': row['spice_level'],
                'eta': estimate,
            })
            if len(found) == 8:
                break
    return found

@router.get('/api/restaurants')
def restaurants(city: str | None = None, cuisine: str | None = None, veg: bool | None = None,
                max_price: float | None = Query(default=None, ge=0), min_rating: float | None = Query(default=None, ge=0, le=5),
                max_eta: int | None = Query(default=None, ge=0), user=Depends(current_user)):
    profile = user['profile']
    check_eta_coordinates(profile, max_eta)
    with closing(connect()) as db:
        rows = db.execute('SELECT * FROM restaurants WHERE LOWER(city) = LOWER(?)', (city or profile['city'],)).fetchall()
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

@router.get('/api/restaurants/{restaurant_id}/menu')
def menu(restaurant_id: str, user=Depends(current_user)):
    with closing(connect()) as db:
        r = db.execute('SELECT * FROM restaurants WHERE id=?', (restaurant_id,)).fetchone()
        if not r: raise HTTPException(404, 'Restaurant not found')
        dishes = db.execute('SELECT * FROM dishes WHERE restaurant_id=?', (restaurant_id,)).fetchall()
        return {**json.loads(r['data_json']), 'dishes': [{**json.loads(d['data_json']), 'eligible': bool(r['is_open'] and eligible(user['profile'], d)), 'eta': eta(user['profile'], r, d)} for d in dishes]}
