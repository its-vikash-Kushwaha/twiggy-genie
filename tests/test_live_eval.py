import json
import unittest

import httpx

from evals.run_live import live_case


class LiveEvaluationTest(unittest.TestCase):
    def setUp(self):
        self.case = {'id':90, 'text':'chicken biryani for two', 'profile':{'city':'Pune','diet':'nonveg','allergens':[],'budget':500}, 'expect':{}}
        self.dishes = {'D1':{'veg_type':'nonveg','jain_friendly':False,'allergens':[]}}
        self.restaurants = {'R1':{'city':'Pune','is_open':True}}
        self.calls = []

    def handler(self, request):
        self.calls.append((request.method, request.url.path, json.loads(request.content) if request.content else None))
        if request.url.path == '/api/eval/token': return httpx.Response(200, json={'token':'test-token'})
        if request.url.path == '/api/genie/chat': return httpx.Response(200, text='event: text\ndata: {"text":"Review your cart"}\n\nevent: done\ndata: {}\n\n', headers={'Content-Type':'text/event-stream'})
        if request.url.path == '/api/cart': return httpx.Response(200, json={'items':[{'dish_id':'D1','restaurant_id':'R1','name':'Chicken Biryani','qty':2}], 'total':2200})
        if request.url.path == '/api/genie/preview': return httpx.Response(200, json={'total':2200})
        if request.url.path == '/api/genie/approve':
            action = json.loads(request.content)['action']
            return httpx.Response(200, json={'status':'confirm_high_total'} if action=='yes' else {'status':'placed','order':{'order_id':'test-order'}})
        if request.url.path.endswith('/cancel'): return httpx.Response(200, json={'status':'CANCELLED'})
        return httpx.Response(404)

    def test_high_total_is_previewed_then_confirmed_twice_and_test_order_cancelled(self):
        with httpx.Client(base_url='https://example.test',transport=httpx.MockTransport(self.handler)) as client:
            result = live_case(client,self.case,self.dishes,self.restaurants)
        self.assertEqual(result['status'], 'pass')
        self.assertTrue(result['high_total_second_step'])
        self.assertTrue(result['cancelled_test_order'])
        flow = [(path, body and body.get('action')) for _,path,body in self.calls if path.startswith('/api/genie/') or path.endswith('/cancel')]
        self.assertEqual(flow, [('/api/genie/chat',None),('/api/genie/preview',None),('/api/genie/approve','yes'),('/api/genie/approve','confirm_high'),('/api/orders/test-order/cancel',None)])

    def test_diet_violation_prevents_checkout(self):
        self.case['profile']['diet']='veg'
        with httpx.Client(base_url='https://example.test',transport=httpx.MockTransport(self.handler)) as client:
            result = live_case(client,self.case,self.dishes,self.restaurants)
        self.assertEqual(result['status'], 'fail')
        self.assertIn('diet', result['violations'])
        self.assertNotIn('/api/genie/preview', [path for _,path,_ in self.calls])


if __name__ == '__main__': unittest.main()
