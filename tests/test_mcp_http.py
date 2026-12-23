import asyncio
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

ROOT = Path(__file__).resolve().parent.parent

class RealMcpTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            cls.port = sock.getsockname()[1]
        cls.base = f'http://127.0.0.1:{cls.port}'
        env = dict(os.environ, TWIGGY_DB_PATH=str(Path(cls.tmp.name) / 'mcp.db'))
        cls.process = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'backend.main:app', '--host', '127.0.0.1', '--port', str(cls.port), '--log-level', 'error'], cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            try:
                if httpx.get(cls.base + '/health', timeout=0.5).status_code == 200: break
            except httpx.HTTPError: time.sleep(0.1)
        else:
            cls.process.terminate(); cls.process.wait(timeout=10); cls.tmp.cleanup()
            raise RuntimeError('MCP test server did not start')

    @classmethod
    def tearDownClass(cls):
        cls.process.terminate()
        cls.process.wait(timeout=10)
        cls.tmp.cleanup()

    def test_real_client_and_confirmation_flow(self):
        async def run():
            async with httpx.AsyncClient() as http:
                self.assertEqual((await http.post(self.base+'/mcp', json={})).status_code,401)
                token=(await http.post(self.base+'/api/eval/token',json={'diet':'veg','allergens':['peanuts'],'city':'Bengaluru','budget':500})).json()['token']
                other=(await http.post(self.base+'/api/eval/token',json={'diet':'veg','city':'Bengaluru'})).json()['token']
                async with httpx.AsyncClient(headers={'Authorization':'Bearer '+token}) as transport:
                    async with streamable_http_client(self.base+'/mcp', http_client=transport) as (read, write, _):
                        async with ClientSession(read, write) as session:
                            await session.initialize()
                            tools=(await session.list_tools()).tools
                            self.assertEqual({t.name for t in tools},{'search_restaurants','get_menu','add_to_cart','view_cart','preview_order','place_order','track_order','cancel_order'})
                            self.assertTrue(all(t.inputSchema and t.outputSchema for t in tools))
                            search=await session.call_tool('search_restaurants',{'city':'Bengaluru','max_price':300})
                            self.assertTrue(search.structuredContent['restaurants'])
                            self.assertTrue(all('description' not in r for r in search.structuredContent['restaurants']))
                            self.assertEqual((await session.call_tool('view_cart',{})).structuredContent['items'],[])
                            invalid_origin=await http.post(self.base+'/mcp',headers={'Authorization':'Bearer '+token,'Origin':'https://evil.example'},json={'jsonrpc':'2.0','id':1,'method':'tools/list'})
                            self.assertEqual(invalid_origin.status_code,403)
                            menu=await session.call_tool('get_menu',{'restaurant_id':'R001'})
                            self.assertFalse(menu.isError)
                            self.assertNotIn('description', menu.structuredContent['restaurant'])
                            self.assertTrue((await session.call_tool('place_order',{'confirmation_id':'invalid'})).isError)
                            self.assertTrue((await session.call_tool('add_to_cart',{'restaurant_id':'R001','dish_id':'D0002'})).isError)
                            add=await session.call_tool('add_to_cart',{'restaurant_id':'R001','dish_id':'D0001','quantity':6})
                            self.assertFalse(add.isError)
                            preview=(await session.call_tool('preview_order',{})).structuredContent
                            self.assertTrue(preview['requires_high_total_confirmation'])
                            cid=preview['confirmation_id']
                            cross=await http.post(self.base+'/api/order/place',headers={'Authorization':'Bearer '+other},json={'confirmation_id':cid,'confirm_high_total':True})
                            self.assertEqual(cross.status_code,422)
                            self.assertTrue((await session.call_tool('place_order',{'confirmation_id':cid})).isError)
                            placed=await session.call_tool('place_order',{'confirmation_id':cid,'confirm_high_total':True})
                            self.assertFalse(placed.isError)
                            oid=placed.structuredContent['order_id']
                            self.assertTrue((await session.call_tool('place_order',{'confirmation_id':cid,'confirm_high_total':True})).isError)
                            self.assertEqual((await session.call_tool('track_order',{'order_id':oid})).structuredContent['status'],'PLACED')
                            self.assertEqual((await http.get(self.base+'/api/orders/'+oid,headers={'Authorization':'Bearer '+other})).status_code,404)
                            self.assertEqual((await session.call_tool('cancel_order',{'order_id':oid})).structuredContent['status'],'CANCELLED')
        asyncio.run(run())

if __name__ == '__main__': unittest.main()
