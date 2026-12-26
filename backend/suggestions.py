from contextlib import closing
from datetime import datetime, timedelta, timezone
import re

from fastapi import APIRouter, Depends

from backend.auth import current_user
from backend.catalog import eligible
from backend.database import connect

router = APIRouter()
INDIA = timezone(timedelta(hours=5, minutes=30))
MEALS = (
    (11, 'Breakfast', r'\b(?:idli|dosa|poha|upma|uttapam|paratha)\b'),
    (15, 'Lunch', r'\b(?:thali|biryani|rice|salad|dal|khichdi)\b'),
    (18, 'Afternoon snack', r'\b(?:samosa|chaat|puri|dabeli|pakora|dhokla)\b'),
    (24, 'Dinner', r'\b(?:biryani|dal|dosa|rice|thali|roti)\b'),
)


@router.get('/api/suggestions')
def meal_suggestions(user=Depends(current_user)):
    hour = datetime.now(INDIA).hour
    meal, pattern = next((label, pattern) for end, label, pattern in MEALS if hour < end)
    profile = user['profile']
    dishes = []
    seen = set()
    with closing(connect()) as db:
        rows = db.execute(
            'SELECT d.*, r.name AS restaurant FROM dishes d JOIN restaurants r ON r.id=d.restaurant_id '
            'WHERE LOWER(r.city)=LOWER(?) AND r.is_open=1 AND d.price<=? ORDER BY d.rating DESC, d.id',
            (profile['city'], profile['budget']),
        )
        for row in rows:
            name = row['name']
            if name.casefold() in seen or not eligible(profile, row) or not re.search(pattern, name, re.I):
                continue
            seen.add(name.casefold())
            dishes.append({key: row[key] for key in ('id', 'restaurant_id', 'restaurant', 'name', 'price')})
            if len(dishes) == 4:
                break
    return {'meal': meal, 'dishes': dishes}
