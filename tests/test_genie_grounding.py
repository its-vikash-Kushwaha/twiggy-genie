import asyncio
import json
import unittest
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from backend import dish_requests, genie, genie_grounding, hinglish


class GroundingTest(unittest.TestCase):
    def setUp(self):
        self.profile = {'diet': 'veg', 'allergens': ['soy'], 'city': 'Pune', 'budget': 500}

    def test_empty_filtered_search_is_not_a_citywide_absence_claim(self):
        reply = genie_grounding.render_reply([('search_restaurants', {'restaurants': []})], self.profile, 'chinese food')
        self.assertIn('city: Pune; cuisine: any', reply)
        self.assertIn('did not verify a Chinese menu option', reply)
        self.assertNotIn('no Chinese restaurants', reply)

    def test_broadened_search_discloses_cuisine_scope(self):
        reply = genie_grounding.render_reply([('search_restaurants', {'restaurants':[{'name':'Kitchen'}], '_filters':{'city':'Pune'}})], self.profile, 'chinese food')
        self.assertIn('cuisine: any', reply)
        self.assertNotIn('Kitchen', reply)

    def test_budget_phrase_is_distinct_from_eta(self):
        self.assertEqual(genie_grounding.requested_budget('dessert under ₹1,500'), 1499.99)
        self.assertEqual(genie_grounding.requested_budget('budget of Rs. 350'), 350)
        self.assertEqual(genie_grounding.requested_budget('Keep it under 350.'), 349.99)
        self.assertIsNone(genie_grounding.requested_budget('arrives in under 30 minutes'))
        self.assertIsNone(genie_grounding.requested_budget('something under 350 calories'))

    def test_hinglish_budget_and_allergy_constraints(self):
        source = 'Mujhe ₹350 ke andar meetha chahiye'
        normalized = hinglish.normalize_constraints(source)
        self.assertEqual(genie_grounding.requested_budget(normalized), 349.99)
        self.assertIn('dessert', normalized)
        self.assertTrue(genie.direct_allergen_conflict(hinglish.normalize_constraints('Anda fried rice chahiye'), ['egg']))
        self.assertFalse(genie.direct_allergen_conflict(hinglish.normalize_constraints('Anda ke bina fried rice chahiye'), ['egg']))
        self.assertIsNone(genie_grounding.requested_budget(hinglish.normalize_constraints('30 minutes ke andar chahiye')))

    def test_catalogue_shortcuts_keep_explicit_constraints(self):
        request = dish_requests.parse('Get me a light vegetarian dinner without soy under ₹390')
        self.assertEqual(request.filters, {'category':'light', 'veg_only':True, 'exclude_allergens':['soy']})
        self.assertEqual(request.quantity, 1)
        self.assertEqual(dish_requests.parse('Order 3 chicken biryanis for dinner').quantity, 3)
        self.assertIsNone(dish_requests.parse('Order 3 chicken biryanis for two'))
        self.assertIsNone(dish_requests.parse('A vegetarian dinner without dairy under ₹350 and extra spicy'))
        self.assertTrue(dish_requests.needs_clarification('I want something tasty'))
        self.assertFalse(dish_requests.needs_clarification('I want something dairy-free'))

    def test_hinglish_cart_keeps_explicit_preview(self):
        cart = {'items': [{'name': 'Dosa', 'qty': 2, 'price': 300}], 'total': 600}
        reply = genie_grounding.render_reply([('set_cart_quantity', cart)], self.profile, 'Do kar do')
        self.assertIn('Aapke cart mein', reply)
        self.assertIn('2 × Dosa', reply)
        self.assertIn('Preview order', reply)
        self.assertIn('₹500.00', reply)

    def test_chinese_restaurant_label_does_not_make_idli_a_match(self):
        restaurant = {'name':'Kitchen','city':'Pune','is_open':True,'cuisine':'Chinese','dishes':[
            {'name':'Idli Sambar','price':100,'allergens':[],'eligible':True},
            {'name':'Veg Manchurian','price':120,'allergens':[],'eligible':True}]}
        reply = genie_grounding.render_reply([('get_menu', {'restaurant': restaurant})], self.profile, 'Chinese food')
        self.assertNotIn('Idli', reply)
        self.assertIn('Veg Manchurian', reply)

    def test_dessert_restaurant_label_does_not_make_dosa_a_match(self):
        observations = [('find_dishes', {'dishes': [
            {'name':'Masala Dosa', 'restaurant':'Sweet Co', 'cuisine':'Desserts', 'price':100, 'allergens':[]},
            {'name':'Fruit Custard', 'restaurant':'Sweet Co', 'cuisine':'Desserts', 'price':120, 'allergens':[]},
        ]})]
        reply = genie_grounding.render_reply(observations, self.profile, 'a dessert under 150')
        self.assertIn('Fruit Custard', reply)
        self.assertNotIn('Masala Dosa', reply)

    def test_only_open_in_city_eligible_menu_items_are_presented(self):
        restaurant = {'name': 'Kitchen', 'city': 'Pune', 'is_open': True, 'dishes': [
            {'name': 'Safe', 'price': 100, 'allergens': [], 'eligible': True},
            {'name': 'Contains soy', 'price': 110, 'allergens': ['soy'], 'eligible': False}]}
        reply = genie_grounding.render_reply([('get_menu', {'restaurant': restaurant})], self.profile, 'dinner')
        self.assertIn('Safe', reply)
        self.assertIn('none listed', reply)
        self.assertIn('cross-contact', reply)
        self.assertNotIn('Contains soy', reply)
        restaurant['is_open'] = False
        self.assertNotIn('Safe', genie_grounding.render_reply([('get_menu', {'restaurant': restaurant})], self.profile, 'dinner'))
        restaurant.update(is_open=True, city='Delhi')
        self.assertNotIn('Safe', genie_grounding.render_reply([('get_menu', {'restaurant': restaurant})], self.profile, 'dinner'))

    def test_cart_and_failed_change_are_reported_honestly(self):
        cart = {'items': [{'name':'Dosa', 'qty':2, 'price':100}], 'total':200}
        reply = genie_grounding.render_reply([('view_cart', cart), ('change_error', {})], self.profile, 'swap')
        self.assertIn('could not be completed', reply)
        self.assertIn('2 × Dosa', reply)
        self.assertIn('Preview order', reply)

    def test_budget_rejection_explains_the_active_limit_and_preserves_cart_summary(self):
        cart = {'items': [{'name':'Vada', 'qty':1, 'price':286}], 'total':286}
        reply = genie_grounding.render_reply([
            ('view_cart', cart), ('budget_error', {'max_total':420}),
        ], self.profile, 'Could you add another serving?')
        self.assertIn('exceed your cart budget of ₹420.00', reply)
        self.assertIn('1 × Vada', reply)
        blocked = genie_grounding.render_reply([('budget_error', {'max_total':420})], self.profile, 'Add another')
        self.assertIn('exceed your cart budget of ₹420.00', blocked)

    def test_specific_food_and_price_do_not_show_unrelated_menu_items(self):
        restaurant = {'name':'Kitchen','city':'Pune','is_open':True,'cuisine':'Street Food','dishes':[
            {'name':'Bhel Puri','price':100,'allergens':[],'eligible':True},
            {'name':'Fruit Custard','price':160,'allergens':[],'eligible':True}]}
        reply = genie_grounding.render_reply([('get_menu',{'restaurant':restaurant})],self.profile,'dessert under 150')
        self.assertNotIn('Bhel Puri',reply)
        self.assertNotIn('Fruit Custard',reply)
        self.assertIn('menus I checked',reply)
        restaurant['dishes'][1]['price'] = 120
        reply = genie_grounding.render_reply([('get_menu',{'restaurant':restaurant})],self.profile,'dessert under 150')
        self.assertIn('Fruit Custard',reply)
        self.assertNotIn('Bhel Puri',reply)

    def test_model_hallucination_is_not_streamed(self):
        class Response:
            status_code = 200
            async def __aenter__(self): return self
            async def __aexit__(self, *args): return False
            async def aiter_lines(self):
                for text in ('There are no Chinese ', 'restaurants in Pune. Try egg-free chicken rice.'):
                    yield 'data: ' + json.dumps({'candidates':[{'content':{'parts':[{'text':text}]}}]})
        class Client:
            async def __aenter__(self): return self
            async def __aexit__(self, *args): return False
            def stream(self, *args, **kwargs): return Response()
        class Session:
            async def list_tools(self): return SimpleNamespace(tools=[])
        @asynccontextmanager
        async def session(_): yield Session()
        async def run():
            return ''.join([item async for item in genie.stream_chat('grounding-test', 'Bearer test', 'chinese food', self.profile)])
        with patch.object(genie, 'mcp_session', session), patch.object(genie.httpx, 'AsyncClient', return_value=Client()), \
             patch.object(genie.config, 'gemini_api_key', return_value='test'), patch.object(genie, 'load_history', return_value=[]), \
             patch.object(genie, 'save_history'), patch.object(genie, 'wait_for_model_slot', new=AsyncMock()):
            output = asyncio.run(run())
        self.assertNotIn('no Chinese restaurants', output)
        self.assertNotIn('chicken rice', output)
        self.assertIn('event: done', output)

    def test_tool_limit_keeps_grounded_cart_visible(self):
        class Response:
            status_code = 200
            async def __aenter__(self): return self
            async def __aexit__(self, *args): return False
            async def aiter_lines(self):
                yield 'data: ' + json.dumps({'candidates':[{'content':{'parts':[{'functionCall':{'name':'view_cart','args':{}}}]}}]})
        class Client:
            async def __aenter__(self): return self
            async def __aexit__(self, *args): return False
            def stream(self, *args, **kwargs): return Response()
        class Session:
            async def list_tools(self): return SimpleNamespace(tools=[])
        @asynccontextmanager
        async def session(_): yield Session()
        async def run():
            return ''.join([item async for item in genie.stream_chat('limit-test', 'Bearer test', 'show cart', self.profile)])
        cart = {'items':[{'name':'Dosa', 'qty':1, 'price':100}], 'total':100}
        with patch.object(genie, 'mcp_session', session), patch.object(genie.httpx, 'AsyncClient', return_value=Client()), \
             patch.object(genie.config, 'gemini_api_key', return_value='test'), patch.object(genie, 'load_history', return_value=[]), \
             patch.object(genie, 'save_history'), patch.object(genie, 'wait_for_model_slot', new=AsyncMock()), \
             patch.object(genie, 'call', new=AsyncMock(return_value=cart)):
            output = asyncio.run(run())
        self.assertIn('tool-call limit', output)
        self.assertIn('Dosa', output)
        self.assertIn('event: done', output)

    def test_explicit_budget_overrides_tool_arguments(self):
        class Response:
            status_code = 200
            async def __aenter__(self): return self
            async def __aexit__(self, *args): return False
            async def aiter_lines(self):
                part = {'functionCall': {'name': 'add_to_cart', 'args': {'max_total': 9999}}}
                yield 'data: ' + json.dumps({'candidates': [{'content': {'parts': [part]}}]})
        class Client:
            async def __aenter__(self): return self
            async def __aexit__(self, *args): return False
            def stream(self, *args, **kwargs): return Response()
        class Session:
            async def list_tools(self): return SimpleNamespace(tools=[])
        @asynccontextmanager
        async def session(_): yield Session()
        async def run():
            async for _ in genie.stream_chat('budget-test', 'Bearer test', 'dessert under 150', self.profile):
                pass
        tool = AsyncMock(side_effect=ValueError('Cart total would exceed the requested budget'))
        with patch.object(genie, 'mcp_session', session), patch.object(genie.httpx, 'AsyncClient', return_value=Client()), \
             patch.object(genie.config, 'gemini_api_key', return_value='test'), patch.object(genie, 'load_history', return_value=[]), \
             patch.object(genie, 'save_history'), patch.object(genie, 'wait_for_model_slot', new=AsyncMock()), \
             patch.object(genie, 'call', new=tool):
            asyncio.run(run())
        self.assertTrue(tool.await_args_list)
        self.assertEqual({call.args[2]['max_total'] for call in tool.await_args_list}, {149.99})

    def test_interactive_model_uses_verified_choices_without_adding(self):
        dish = {'id':'D1', 'restaurant_id':'R1', 'name':'Idli', 'restaurant':'Idli House',
                'cuisine':'South Indian', 'price':80, 'allergens':[], 'spice_level':0, 'eta':20}
        replies = iter([
            [{'functionCall':{'name':'add_to_cart', 'args':{'dish_id':'D1'}}},
             {'functionCall':{'name':'find_dishes', 'args':{'name_terms':['idli']}}}],
            [{'text':'Invented restaurant and dish'}],
        ])

        class Response:
            status_code = 200
            async def __aenter__(self): return self
            async def __aexit__(self, *args): return False
            async def aiter_lines(self):
                yield 'data: ' + json.dumps({'candidates':[{'content':{'parts':next(replies)}}]})

        class Client:
            async def __aenter__(self): return self
            async def __aexit__(self, *args): return False
            def stream(self, *args, **kwargs): return Response()

        class Session:
            async def list_tools(self): return SimpleNamespace(tools=[])

        @asynccontextmanager
        async def session(_): yield Session()

        async def run():
            return ''.join([item async for item in genie.stream_chat(
                'interactive-test', 'Bearer test', 'Find idli without peanuts', self.profile, interactive=True,
            )])

        tool = AsyncMock(return_value={'dishes':[dish]})
        choices = {'selection_id':'pending-choice', 'options':[dish]}
        with patch.object(genie, 'mcp_session', session), patch.object(genie.httpx, 'AsyncClient', return_value=Client()), \
             patch.object(genie.config, 'gemini_api_key', return_value='test'), patch.object(genie, 'load_history', return_value=[]), \
             patch.object(genie, 'save_history'), patch.object(genie, 'wait_for_model_slot', new=AsyncMock()), \
             patch.object(genie, 'call', new=tool), patch.object(genie.genie_choices, 'clear'), \
             patch.object(genie.genie_choices, 'offer', return_value=choices) as offer:
            output = asyncio.run(run())
        self.assertEqual([(call.args[1], call.args[2]) for call in tool.await_args_list], [
            ('find_dishes', {'name_terms':['idli'], 'exclude_allergens':['peanut']}),
        ])
        self.assertEqual(offer.call_args.args[1], [dish])
        self.assertIn('event: choices', output)
        self.assertNotIn('event: cart', output)
        self.assertNotIn('Invented restaurant', output)


if __name__ == '__main__': unittest.main()
