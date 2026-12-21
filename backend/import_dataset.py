import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = (
    'CREATE TABLE IF NOT EXISTS restaurants (id TEXT PRIMARY KEY, name TEXT NOT NULL, city TEXT NOT NULL, cuisine TEXT NOT NULL, description TEXT NOT NULL, latitude REAL NOT NULL, longitude REAL NOT NULL, rating REAL NOT NULL, is_open INTEGER NOT NULL CHECK(is_open IN (0,1)), data_json TEXT NOT NULL);'
    'CREATE TABLE IF NOT EXISTS dishes (id TEXT PRIMARY KEY, restaurant_id TEXT NOT NULL REFERENCES restaurants(id), name TEXT NOT NULL, veg_type TEXT NOT NULL, jain_friendly INTEGER NOT NULL, spice_level INTEGER NOT NULL, allergens_json TEXT NOT NULL, price REAL NOT NULL, prep_minutes INTEGER NOT NULL, rating REAL NOT NULL, data_json TEXT NOT NULL);'
    'CREATE INDEX IF NOT EXISTS idx_restaurant_city ON restaurants(city);'
    'CREATE INDEX IF NOT EXISTS idx_dish_restaurant ON dishes(restaurant_id);'
)

def import_dataset(source: Path, database: Path) -> tuple[int, int]:
    restaurants = json.loads((source / 'restaurants.json').read_text(encoding='utf-8'))
    dishes = json.loads((source / 'dishes.json').read_text(encoding='utf-8'))
    with closing(sqlite3.connect(database)) as db:
        db.execute('PRAGMA foreign_keys = ON')
        db.executescript(SCHEMA)
        with db:
            db.execute('DELETE FROM dishes')
            db.execute('DELETE FROM restaurants')
            db.executemany('INSERT INTO restaurants VALUES (?,?,?,?,?,?,?,?,?,?)', [
                (r['id'], r['name'], r['city'], r['cuisine'], r['description'], r['lat'], r['lng'],
                 r['rating'], int(r['is_open']), json.dumps(r, ensure_ascii=False)) for r in restaurants])
            db.executemany('INSERT INTO dishes VALUES (?,?,?,?,?,?,?,?,?,?,?)', [
                (d['id'], d['restaurant_id'], d['name'], d['veg_type'], int(d['jain_friendly']),
                 d['spice_level'], json.dumps(d['allergens'], ensure_ascii=False), d['price'],
                 d['prep_minutes'], d['rating'], json.dumps(d, ensure_ascii=False)) for d in dishes])
    return len(restaurants), len(dishes)

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', type=Path, default=ROOT / 'twiggy_genie_v1')
    parser.add_argument('--database', type=Path, default=ROOT / 'twiggy.db')
    args = parser.parse_args()
    print('Imported %d restaurants and %d dishes' % import_dataset(args.source, args.database))
