import asyncio
import json
import unittest
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from backend import genie, genie_grounding


class GroundingTest(unittest.TestCase):
    def setUp(self):
        self.profile = {'diet': 'veg', 'allergens': ['soy'], 'city': 'Pune', 'budget': 500}

    def test_empty_filtered_search_is_not_a_citywide_absence_claim(self):
        reply = genie_grounding.render_reply([('search_restaurants', {'restaurants': []})], self.profile, 'chinese food')
        self.assertIn('city: Pune; cuisine: any', reply)
        self.assertIn('no eligible results', reply)
        self.assertNotIn('no Chinese restaurants', reply)

    def test_broadened_search_discloses_cuisine_scope(self):
        reply = genie_grounding.render_reply([('search_restaurants', {'restaurants':[{'name':'Kitchen'}], '_filters':{'city':'Pune'}})], self.profile, 'chinese food')
        self.assertIn('cuisine: any', reply)
        self.assertIn('Kitchen', reply)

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


if __name__ == '__main__': unittest.main()
