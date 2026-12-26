import asyncio
import json
import unittest
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from backend import genie


class Response:
    def __init__(self, status, details=(), headers=None):
        self.status_code = status
        self.details = list(details)
        self.headers = headers or {}
    async def __aenter__(self): return self
    async def __aexit__(self, *args): return False
    async def aread(self): return b''
    def json(self): return {'error': {'details': self.details}}
    async def aiter_lines(self):
        yield 'data: '+json.dumps({'candidates':[{'content':{'parts':[{'text':'Hello'}]}}]})

class Client:
    def __init__(self, statuses): self.statuses=statuses; self.calls=0
    async def __aenter__(self): return self
    async def __aexit__(self, *args): return False
    def stream(self, *args, **kwargs):
        status=self.statuses[self.calls]; self.calls+=1
        return status if isinstance(status, Response) else Response(status)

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
             patch.object(genie.asyncio,'sleep',new=AsyncMock()) as sleep:
            output=asyncio.run(run())
        self.retry_delays = [call.args[0] for call in sleep.await_args_list]
        return client.calls, ''.join(output)

    def test_transient_error_retries_before_response(self):
        calls,output=self.run_chat([429,503,200])
        self.assertEqual(calls,3)
        self.assertIn('event: done',output)

    def test_nontransient_error_is_not_retried(self):
        calls,output=self.run_chat([400])
        self.assertEqual(calls,1)
        self.assertIn('HTTP 400',output)

    def test_daily_exhaustion_does_not_spin_or_expose_provider_details(self):
        failure = Response(429, [
            {'@type':'type.googleapis.com/google.rpc.QuotaFailure', 'violations':[
                {'quotaId':'GenerateRequestsPerDayPerProjectPerModel-FreeTier', 'subject':'internal-project'},
            ]},
            {'@type':'type.googleapis.com/google.rpc.RetryInfo', 'retryDelay':'5523s'},
        ])
        calls, output = self.run_chat([failure])
        self.assertEqual((calls, self.retry_delays), (1, []))
        self.assertIn('gemini_daily_quota', output)
        self.assertNotIn('internal-project', output)

    def test_short_retry_uses_largest_provider_hint(self):
        limited = Response(429, [{'@type':'type.googleapis.com/google.rpc.RetryInfo', 'retryDelay':'12.5s'}],
                           {'Retry-After':'9'})
        calls, output = self.run_chat([limited, 200])
        self.assertEqual((calls, self.retry_delays), (2, [12.5]))
        self.assertIn('event: done', output)

    def test_long_retry_hint_ends_request_without_sleeping(self):
        calls, output = self.run_chat([Response(429, headers={'Retry-After':'90'})])
        self.assertEqual((calls, self.retry_delays), (1, []))
        self.assertIn('gemini_rate_limit', output)

if __name__ == '__main__': unittest.main()
