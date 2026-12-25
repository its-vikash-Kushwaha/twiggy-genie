import asyncio
import json
import unittest
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from backend import genie


class Response:
    def __init__(self, status): self.status_code=status
    async def __aenter__(self): return self
    async def __aexit__(self, *args): return False
    async def aiter_lines(self):
        yield 'data: '+json.dumps({'candidates':[{'content':{'parts':[{'text':'Hello'}]}}]})

class Client:
    def __init__(self, statuses): self.statuses=statuses; self.calls=0
    async def __aenter__(self): return self
    async def __aexit__(self, *args): return False
    def stream(self, *args, **kwargs):
        status=self.statuses[self.calls]; self.calls+=1
        return Response(status)

class Session:
    async def list_tools(self): return SimpleNamespace(tools=[])

@asynccontextmanager
async def fake_session(_authorization):
    yield Session()

class GenieRetryTest(unittest.TestCase):
    def run_chat(self, statuses):
        client=Client(statuses)
        profile={'diet':'veg','allergens':[],'city':'Bengaluru','budget':500}
        async def run(): return [item async for item in genie.stream_chat('user','Bearer test','Hello',profile)]
        with patch.object(genie,'mcp_session',fake_session), patch.object(genie.httpx,'AsyncClient',return_value=client), \
             patch.object(genie.config,'gemini_api_key',return_value='test-key'), patch.object(genie,'load_history',return_value=[]), \
             patch.object(genie,'save_history'), patch.object(genie,'wait_for_model_slot',new=AsyncMock()), \
             patch.object(genie.asyncio,'sleep',new=AsyncMock()):
            output=asyncio.run(run())
        return client.calls, ''.join(output)

    def test_transient_error_retries_before_response(self):
        calls,output=self.run_chat([429,503,200])
        self.assertEqual(calls,3)
        self.assertIn('event: done',output)

    def test_nontransient_error_is_not_retried(self):
        calls,output=self.run_chat([400])
        self.assertEqual(calls,1)
        self.assertIn('HTTP 400',output)

if __name__ == '__main__': unittest.main()
