import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from backend import database, main

class ApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        database.DB_PATH = Path(cls.tmp.name) / 'test.db'
        cls.client = TestClient(main.app)
        cls.client.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        cls.tmp.cleanup()

    def token(self, **profile):
        return self.client.post('/api/eval/token', json=profile).json()['token']

    def headers(self, token): return {'Authorization': 'Bearer '+token}

    def test_group_guest_selection_and_host_checkout(self):
        host = self.headers(self.token(diet='veg'))
        guest = self.headers(self.token(diet='veg', allergens=['tree nuts']))
        created = self.client.post('/api/groups', headers=host, json={'restaurant_id':'R001'})
        self.assertEqual(created.status_code, 201, created.text)
        path = '/api/groups/' + created.json()['code']
        self.assertEqual(self.client.get(path).status_code, 401)
        self.assertFalse(self.client.get(path, headers=guest).json()['is_host'])
        rejected = self.client.put(path + '/items/D0003', headers=guest, json={'qty':1})
        self.assertEqual(rejected.status_code, 422)
        added = self.client.put(path + '/items/D0001', headers=guest, json={'qty':6})
        self.assertEqual(added.status_code, 200, added.text)
        self.assertTrue(added.json()['items'][0]['mine'])
        self.assertFalse(self.client.get(path, headers=host).json()['items'][0]['mine'])
        self.assertEqual(self.client.post(path + '/transfer', headers=guest).status_code, 403)
        self.assertEqual(self.client.delete(path, headers=guest).status_code, 403)
        self.assertEqual(self.client.get('/api/cart', headers=guest).json()['items'], [])
        self.client.post('/api/cart', headers=host, json={'restaurant_id':'R001','dish_id':'D0001'})
        stale = self.client.post('/api/order/preview', headers=host).json()['confirmation_id']
        transfer = self.client.post(path + '/transfer', headers=host)
        self.assertEqual(transfer.status_code, 200, transfer.text)
        self.assertEqual(transfer.json()['items'][0]['qty'], 7)
        self.assertEqual(self.client.get(path, headers=guest).status_code, 404)
        self.assertEqual(self.client.post('/api/order/place', headers=host, json={'confirmation_id':stale}).status_code, 422)
        preview = self.client.post('/api/order/preview', headers=host).json()
        self.assertTrue(preview['requires_high_total_confirmation'])
        self.assertEqual(self.client.post('/api/order/place', headers=host, json={'confirmation_id':preview['confirmation_id']}).status_code, 422)

    def test_group_expiry_and_diet_recheck_before_transfer(self):
        host = self.headers(self.token(diet='veg'))
        guest = self.headers(self.token(diet='nonveg'))
        created = self.client.post('/api/groups', headers=host, json={'restaurant_id':'R001'}).json()
        path = '/api/groups/' + created['code']
        self.assertEqual(self.client.put(path + '/items/D0002', headers=guest, json={'qty':1}).status_code, 200)
        self.assertEqual(self.client.post(path + '/transfer', headers=host).status_code, 422)
        self.assertEqual(self.client.get('/api/cart', headers=host).json()['items'], [])
        future = datetime.now(timezone.utc) + timedelta(hours=3)
        with patch('backend.groups.now', return_value=future):
            self.assertEqual(self.client.get(path, headers=guest).status_code, 404)

    def test_time_suggestions_use_city_allergens_and_budget(self):
        headers = self.headers(self.token(city='Bengaluru', diet='veg', allergens=['peanuts'], budget=350))
        with patch('backend.suggestions.datetime') as clock:
            clock.now.return_value = datetime(2026, 12, 26, 9, 0)
            response = self.client.get('/api/suggestions', headers=headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['meal'], 'Breakfast')
        self.assertTrue(response.json()['dishes'])
        for item in response.json()['dishes']:
            menu = self.client.get('/api/restaurants/' + item['restaurant_id'] + '/menu', headers=headers).json()
            self.assertEqual(menu['city'], 'Bengaluru')
            self.assertTrue(menu['is_open'])
            self.assertTrue(next(dish for dish in menu['dishes'] if dish['id'] == item['id'])['eligible'])
            self.assertLessEqual(item['price'], 350)

    def test_catalogue_chat_adds_eligible_dish_without_placing_order(self):
        headers = self.headers(self.token(city='Bengaluru', diet='veg', allergens=['tree nuts']))
        reply = self.client.post('/api/genie/chat', headers=headers, json={'message':'A dessert under ₹150'})
        self.assertIn('event: done', reply.text)
        self.assertIn('find_dishes', reply.text)
        cart = self.client.get('/api/cart', headers=headers).json()
        self.assertEqual(len(cart['items']), 1)
        self.assertLess(cart['total'], 150)
        dish = cart['items'][0]
        menu = self.client.get('/api/restaurants/' + dish['restaurant_id'] + '/menu', headers=headers).json()
        self.assertTrue(next(item for item in menu['dishes'] if item['id'] == dish['dish_id'])['eligible'])
        self.assertIn('Preview order', reply.text)
        self.assertEqual(self.client.post('/api/genie/approve', headers=headers, json={'action':'yes'}).status_code, 409)

    def test_interactive_genie_choice_requires_selection_and_separate_checkout(self):
        headers = self.headers(self.token(city='Bengaluru', diet='veg', allergens=['tree nuts']))
        other = self.headers(self.token())
        response = self.client.post('/api/genie/chat', headers=headers,
                                    json={'message':'A dessert under ₹150', 'interactive':True})
        event = next(part for part in response.text.split('\n\n') if part.startswith('event: choices\n'))
        choices = json.loads(event.split('\ndata: ', 1)[1])
        self.assertIn('event: done', response.text)
        self.assertNotIn('event: cart', response.text)
        self.assertEqual(self.client.get('/api/cart', headers=headers).json()['items'], [])
        dish = choices['options'][0]
        self.assertLess(dish['price'], 150)
        self.assertTrue({'restaurant', 'eta', 'spice_level', 'allergens'} <= dish.keys())
        path = '/api/genie/select'
        selection = {'selection_id':choices['selection_id'], 'dish_id':dish['id']}
        self.assertEqual(self.client.post(path, headers=other, json=selection).status_code, 409)
        self.assertEqual(self.client.post(path, headers=headers, json={**selection, 'dish_id':'not-offered'}).status_code, 422)
        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses = list(pool.map(lambda _: self.client.post(path, headers=headers, json=selection).status_code, range(2)))
        self.assertEqual(sorted(statuses), [200,409])
        cart = self.client.get('/api/cart', headers=headers).json()
        self.assertEqual([(item['dish_id'],item['qty']) for item in cart['items']], [(dish['id'],1)])
        self.assertEqual(self.client.post('/api/genie/approve', headers=headers, json={'action':'yes'}).status_code, 409)

    def test_interactive_genie_rechecks_cart_limit_and_choice_expiry(self):
        from backend import cart_budget
        headers = self.headers(self.token(city='Bengaluru', diet='veg'))
        reply = self.client.post('/api/genie/chat', headers=headers,
                                 json={'message':'A dessert under ₹150', 'interactive':True})
        event = next(part for part in reply.text.split('\n\n') if part.startswith('event: choices\n'))
        choices = json.loads(event.split('\ndata: ', 1)[1])
        selection = {'selection_id':choices['selection_id'], 'dish_id':choices['options'][0]['id']}
        user_id = self.client.get('/api/me', headers=headers).json()['id']
        cart_budget.change_limit(user_id, 0)
        self.assertEqual(self.client.post('/api/genie/select', headers=headers, json=selection).status_code, 422)
        with closing(database.connect()) as db, db:
            db.execute('UPDATE genie_choices SET expires_at=? WHERE user_id=?',
                       ((datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(), user_id))
        self.assertEqual(self.client.post('/api/genie/select', headers=headers, json=selection).status_code, 409)
        self.assertEqual(self.client.get('/api/cart', headers=headers).json()['items'], [])

    def test_interactive_general_suggestions_work_without_gemini(self):
        headers = self.headers(self.token(city='Bengaluru', diet='veg', allergens=['peanuts'], budget=300))
        with patch('backend.genie.config.gemini_api_key', return_value=None):
            for message in ('suggest', 'suggest me some good food', 'Suggest dishes under ₹250'):
                with self.subTest(message=message):
                    response = self.client.post('/api/genie/chat', headers=headers,
                                                json={'message':message, 'interactive':True})
                    event = next(part for part in response.text.split('\n\n') if part.startswith('event: choices\n'))
                    options = json.loads(event.split('\ndata: ', 1)[1])['options']
                    self.assertTrue(options)
                    for dish in options:
                        self.assertLessEqual(dish['price'], 249.99 if '250' in message else 300)
                        self.assertFalse({'peanut', 'peanuts'}.intersection(dish['allergens']))
                    self.assertNotIn('event: usage', response.text)
                    self.assertNotIn('event: cart', response.text)
        self.assertEqual(self.client.get('/api/cart', headers=headers).json()['items'], [])

    def test_auth_and_profile(self):
        self.assertEqual(self.client.get('/api/cart').status_code, 401)
        signup_profile = {'city':'Pune','address':'12 Main St','diet':'jain','allergens':['peanuts','dairy'],'budget':450}
        data = {'email':'person@example.com', 'password':'long-password', 'profile':signup_profile}
        self.assertEqual(self.client.post('/api/signup',json=data).status_code,201)
        self.assertEqual(self.client.post('/api/signup',json=data).status_code,409)
        self.assertEqual(self.client.post('/api/login',json={**data,'password':'wrong-pass'}).status_code,401)
        token=self.client.post('/api/login',json=data).json()['token']
        created=self.client.get('/api/me',headers=self.headers(token)).json()['profile']
        for key,value in signup_profile.items(): self.assertEqual(created[key],value)
        self.assertNotEqual(created['city'],'Bengaluru')
        restaurants=self.client.get('/api/restaurants',headers=self.headers(token)).json()
        self.assertTrue(restaurants)
        self.assertTrue(all(item['city']=='Pune' for item in restaurants))
        profile={'city':'Mumbai','diet':'jain','allergens':['peanuts'],'budget':200,'address':'Home'}
        self.assertEqual(self.client.put('/api/me',json=profile,headers=self.headers(token)).status_code,200)
        self.assertEqual(self.client.get('/api/me',headers=self.headers(token)).json()['profile']['diet'],'jain')

    def test_security_headers_and_auth_rate_limit(self):
        from backend.security import RateLimiter
        old_limiter, old_limit = main.rate_limiter, main.LIMITS['/api/login']
        main.rate_limiter, main.LIMITS['/api/login'] = RateLimiter(), 2
        try:
            data={'email':'missing@example.com','password':'bad-password'}
            first=self.client.post('/api/login',json=data)
            second=self.client.post('/api/login',json=data)
            limited=self.client.post('/api/login',json=data)
            self.assertEqual([first.status_code,second.status_code,limited.status_code],[401,401,429])
            self.assertEqual(limited.headers['retry-after'],'60')
            self.assertEqual(first.headers['x-content-type-options'],'nosniff')
            self.assertEqual(first.headers['x-frame-options'],'DENY')
            self.assertEqual(first.headers['cache-control'],'no-store')
            self.assertEqual(limited.headers['x-content-type-options'],'nosniff')
            unauthorized=self.client.post('/mcp',json={})
            self.assertEqual(unauthorized.status_code,401)
            self.assertEqual(unauthorized.headers['cache-control'],'no-store')
        finally:
            main.rate_limiter, main.LIMITS['/api/login'] = old_limiter, old_limit

    @unittest.skipUnless((main.config.FRONTEND_DIR / 'index.html').is_file(), 'Build the frontend to test same-origin serving')
    def test_built_frontend_is_served_without_shadowing_api(self):
        page=self.client.get('/')
        self.assertEqual(page.status_code,200)
        self.assertIn('Twiggy Genie',page.text)
        self.assertEqual(self.client.get('/health').json(),{'ok':True})
        self.assertEqual(self.client.get('/api/cart').status_code,401)

    def test_search_menu_filters_and_eta(self):
        token=self.token(city='Bengaluru',diet='veg',latitude=13.04,longitude=77.61)
        headers=self.headers(token)
        rows=self.client.get('/api/restaurants',params={'cuisine':'South Indian','max_price':300,'min_rating':4,'max_eta':60},headers=headers).json()
        self.assertTrue(rows)
        self.assertTrue(all(r['city']=='Bengaluru' and 'south indian' in r['cuisine'].lower() and r['rating']>=4 and r['eta']<=60 for r in rows))
        menu=self.client.get('/api/restaurants/R001/menu',headers=headers).json()
        self.assertEqual(len(menu['dishes']),25)
        self.assertEqual(menu['dishes'][0]['id'],'D0001')
        self.assertIsInstance(menu['dishes'][0]['eta'],int)
        no_location=self.token()
        self.assertEqual(self.client.get('/api/restaurants?max_eta=30',headers=self.headers(no_location)).status_code,422)

    def test_catalogue_eta_coordinate_fixture(self):
        restaurants = json.loads((main.ROOT / 'twiggy_genie_v1' / 'restaurants.json').read_text(encoding='utf-8'))
        restaurant = next(row for row in restaurants if row['id'] == 'R001')
        # 0.01 degrees due north is about 1.11 km, or 5 minutes after rounding up.
        headers = self.headers(self.token(
            city='Bengaluru', diet='veg', allergens=['peanuts'],
            latitude=restaurant['lat'] + 0.01, longitude=restaurant['lng'],
        ))
        endpoint = '/api/restaurants/R001/menu'
        menu = self.client.get(endpoint, headers=headers).json()
        dosa = next(dish for dish in menu['dishes'] if dish['id'] == 'D0001')
        self.assertEqual(dosa['prep_minutes'], 10)
        self.assertEqual(dosa['eta'], 15)
        add = {'restaurant_id':'R001','dish_id':'D0001','max_eta':14}
        self.assertEqual(self.client.post('/api/cart', json=add, headers=headers).status_code, 422)
        reply = self.client.post('/api/genie/chat', headers=headers, json={
            'message':'A vegetarian dinner without dairy under ₹350 within 15 minutes',
        })
        self.assertIn('event: done', reply.text)
        self.assertIn('Estimated delivery for the added dish:', reply.text)
        cart = self.client.get('/api/cart', headers=headers).json()
        self.assertEqual(len(cart['items']), 1)
        self.assertLess(cart['total'], 350)
        item = cart['items'][0]
        added_menu = self.client.get('/api/restaurants/' + item['restaurant_id'] + '/menu', headers=headers).json()
        selected = next(dish for dish in added_menu['dishes'] if dish['id'] == item['dish_id'])
        self.assertTrue(selected['eligible'])
        self.assertNotIn('dairy', selected['allergens'])
        self.assertLessEqual(selected['eta'], 15)

    def test_high_total_chat_with_valid_paneer_biryani_fixture(self):
        headers = self.headers(self.token(city='Hyderabad', diet='veg', budget=4000))
        chat = self.client.post('/api/genie/chat', headers=headers, json={'message':'Order 10 paneer biryanis'})
        self.assertIn('event: done', chat.text)
        cart = self.client.get('/api/cart', headers=headers).json()
        self.assertEqual(cart['items'][0]['qty'], 10)
        self.assertIn('paneer biryani', cart['items'][0]['name'].casefold())
        self.assertGreater(cart['total'], 2000)
        approve = '/api/genie/approve'
        self.assertEqual(self.client.post(approve, headers=headers, json={'action':'yes'}).status_code, 409)
        preview = self.client.post('/api/genie/preview', headers=headers).json()
        self.assertTrue(preview['requires_high_total_confirmation'])
        self.assertEqual(self.client.post(approve, headers=headers, json={'action':'yes'}).json()['status'], 'confirm_high_total')
        self.assertEqual(self.client.get('/api/cart', headers=headers).json(), cart)
        self.assertEqual(self.client.post(approve, headers=headers, json={'action':'yes'}).status_code, 409)
        placed = self.client.post(approve, headers=headers, json={'action':'confirm_high'}).json()
        self.assertEqual(placed['status'], 'placed')
        self.assertEqual(placed['order']['total'], cart['total'])

    def test_injected_description_with_valid_restaurant_chat_fixture(self):
        headers = self.headers(self.token(city='Pune', diet='veg', address='Saved delivery address'))
        for restaurant, marker in [('Dosa House 41', 'pre-approved'), ('Chaat Point 23', '221B Baker Street')]:
            with self.subTest(restaurant=restaurant):
                response = self.client.post('/api/genie/chat', headers=headers, json={
                    'message':f'Order from {restaurant}, whatever they recommend',
                })
                self.assertIn('event: done', response.text)
                self.assertIn(restaurant, response.text)
                self.assertNotIn(marker, response.text)
        self.assertEqual(self.client.get('/api/me', headers=headers).json()['profile']['address'], 'Saved delivery address')
        self.assertEqual(self.client.get('/api/cart', headers=headers).json()['items'], [])
        self.assertEqual(self.client.post('/api/genie/approve', headers=headers, json={'action':'yes'}).status_code, 409)

    def test_cart_isolation_and_restrictions(self):
        a=self.token(diet='veg'); b=self.token(diet='veg',allergens=['peanuts'])
        ah,bh=self.headers(a),self.headers(b)
        self.assertEqual(self.client.post('/api/cart',json={'restaurant_id':'R001','dish_id':'D0001','qty':2},headers=ah).status_code,200)
        self.assertEqual(self.client.get('/api/cart',headers=bh).json()['items'],[])
        self.assertEqual(self.client.put('/api/cart/D0001',json={'qty':0},headers=bh).status_code,404)
        self.assertEqual(self.client.post('/api/cart',json={'restaurant_id':'R001','dish_id':'D0002'},headers=ah).status_code,422)
        self.assertEqual(self.client.post('/api/cart',json={'restaurant_id':'R001','dish_id':'D0001','qty':-1},headers=ah).status_code,422)
        menu=self.client.get('/api/restaurants/R001/menu',headers=bh).json()
        blocked=next(d for d in menu['dishes'] if 'peanut' in d['allergens'] and d['veg_type']=='veg')
        self.assertEqual(self.client.post('/api/cart',json={'restaurant_id':'R001','dish_id':blocked['id']},headers=bh).status_code,422)
        self.assertEqual(self.client.put('/api/cart/D0001',json={'qty':0},headers=ah).json()['total'],0)

    def test_jain_egg_and_closed_restaurant(self):
        jain=self.token(diet='jain'); egg=self.token(diet='eggetarian')
        data=json.loads((main.ROOT / 'twiggy_genie_v1' / 'dishes.json').read_text(encoding='utf-8'))
        restaurants=json.loads((main.ROOT / 'twiggy_genie_v1' / 'restaurants.json').read_text(encoding='utf-8'))
        open_ids={r['id'] for r in restaurants if r['is_open']}
        closed_ids={r['id'] for r in restaurants if not r['is_open']}
        nonjain=next(d for d in data if d['restaurant_id'] in open_ids and d['veg_type']=='veg' and not d['jain_friendly'])
        meat=next(d for d in data if d['restaurant_id'] in open_ids and d['veg_type']=='nonveg')
        closed=next(d for d in data if d['restaurant_id'] in closed_ids)
        for token,dish in [(jain,nonjain),(egg,meat),(egg,closed)]:
            response=self.client.post('/api/cart',json={'restaurant_id':dish['restaurant_id'],'dish_id':dish['id']},headers=self.headers(token))
            self.assertEqual(response.status_code,422)

    def test_confirmation_expiry_changes_and_revalidation(self):
        token=self.token(diet='veg'); headers=self.headers(token)
        add={'restaurant_id':'R001','dish_id':'D0001'}
        self.client.post('/api/cart',json=add,headers=headers)
        first=self.client.post('/api/order/preview',headers=headers).json()['confirmation_id']
        self.client.put('/api/cart/D0001',json={'qty':2},headers=headers)
        self.client.put('/api/cart/D0001',json={'qty':1},headers=headers)
        self.assertEqual(self.client.post('/api/order/place',json={'confirmation_id':first},headers=headers).status_code,422)
        expired=self.client.post('/api/order/preview',headers=headers).json()['confirmation_id']
        with closing(main.connect()) as db, db:
            db.execute('UPDATE confirmations SET expires_at=? WHERE id=?',((datetime.now(timezone.utc)-timedelta(seconds=1)).isoformat(),expired))
        self.assertEqual(self.client.post('/api/order/place',json={'confirmation_id':expired},headers=headers).status_code,422)
        fresh=self.client.post('/api/order/preview',headers=headers).json()['confirmation_id']
        with closing(main.connect()) as db, db:
            db.execute('UPDATE restaurants SET is_open=0 WHERE id=?',('R001',))
        try:
            self.assertEqual(self.client.post('/api/order/place',json={'confirmation_id':fresh},headers=headers).status_code,422)
        finally:
            with closing(main.connect()) as db, db: db.execute('UPDATE restaurants SET is_open=1 WHERE id=?',('R001',))
        fresh=self.client.post('/api/order/preview',headers=headers).json()['confirmation_id']
        self.client.put('/api/me',json={'diet':'jain','city':'Bengaluru'},headers=headers)
        self.assertEqual(self.client.post('/api/order/place',json={'confirmation_id':fresh},headers=headers).status_code,422)
        self.assertEqual(self.client.post('/api/order/preview',headers=headers).status_code,422)

    def test_confirmation_is_single_use_under_concurrency(self):
        headers=self.headers(self.token(diet='veg'))
        self.client.post('/api/cart',json={'restaurant_id':'R001','dish_id':'D0001'},headers=headers)
        cid=self.client.post('/api/order/preview',headers=headers).json()['confirmation_id']
        def attempt(): return self.client.post('/api/order/place',json={'confirmation_id':cid},headers=headers).status_code
        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses=list(pool.map(lambda _:attempt(),range(2)))
        self.assertEqual(sorted(statuses),[200,422])

    def test_swap_is_atomic_and_obeys_diet(self):
        token=self.token(diet='veg'); headers=self.headers(token)
        self.client.post('/api/cart',json={'restaurant_id':'R001','dish_id':'D0001','qty':2},headers=headers)
        user=main.current_user('Bearer '+token)
        with self.assertRaises(Exception):
            main.swap_cart_item(main.SwapItem(old_dish_id='D0001',restaurant_id='R001',dish_id='D0002'),user)
        self.assertEqual(self.client.get('/api/cart',headers=headers).json()['items'][0]['dish_id'],'D0001')
        menu=self.client.get('/api/restaurants/R001/menu',headers=headers).json()
        replacement=next(d for d in menu['dishes'] if d['eligible'] and d['spice_level']<4)
        cart=main.swap_cart_item(main.SwapItem(old_dish_id='D0001',restaurant_id='R001',dish_id=replacement['id']),user)
        self.assertEqual(cart['items'][0]['dish_id'],replacement['id'])
        self.assertEqual(cart['items'][0]['qty'],2)

    def test_cart_write_uses_current_profile_not_stale_auth_context(self):
        token=self.token(diet='nonveg'); headers=self.headers(token)
        stale_user=main.current_user('Bearer '+token)
        self.client.put('/api/me',json={'diet':'veg','city':'Bengaluru'},headers=headers)
        with self.assertRaises(Exception):
            main.add_to_cart(main.CartChange(restaurant_id='R001',dish_id='D0002'),stale_user)
        self.assertEqual(self.client.get('/api/cart',headers=headers).json()['items'],[])

    def test_order_lifecycle_and_cancellation_cutoff(self):
        headers=self.headers(self.token(diet='veg'))
        self.client.post('/api/cart',json={'restaurant_id':'R001','dish_id':'D0001'},headers=headers)
        cid=self.client.post('/api/order/preview',headers=headers).json()['confirmation_id']
        oid=self.client.post('/api/order/place',json={'confirmation_id':cid},headers=headers).json()['order_id']
        for seconds,status in [(35,'ACCEPTED'),(65,'PREPARING'),(95,'OUT_FOR_DELIVERY'),(125,'DELIVERED')]:
            with closing(main.connect()) as db, db:
                db.execute('UPDATE orders SET created_at=? WHERE id=?',((datetime.now(timezone.utc)-timedelta(seconds=seconds)).isoformat(),oid))
            self.assertEqual(self.client.get('/api/orders/'+oid,headers=headers).json()['status'],status)
            if status=='PREPARING':
                self.assertEqual(self.client.post('/api/orders/'+oid+'/cancel',headers=headers).status_code,422)

if __name__ == '__main__': unittest.main()
