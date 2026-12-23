# Day 3: MCP and orders

Install dependencies with `python -m pip install -r backend/requirements-dev.txt` and start the API from the repository root with `python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000`. The SDK Streamable HTTP endpoint is `http://127.0.0.1:8000/mcp`. Tests: `python -m unittest discover -s tests -v`.

Obtain a test bearer token:

```powershell
$body = @{diet='veg'; allergens=@('peanuts'); city='Bengaluru'; budget=500} | ConvertTo-Json
$token = (Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/eval/token -ContentType 'application/json' -Body $body).token
```

Configure a Streamable HTTP MCP client with the endpoint URL and `Authorization: Bearer <token>`. Do not publish the token. The runnable client test at `tests/test_mcp_http.py` uses the official Python MCP client against a real local HTTP server; it starts and stops its own server.

The eight tools are `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order` and `cancel_order`. Every request requires a valid user bearer token. Preview returns a user-bound confirmation ID that expires after five minutes; edits and profile changes invalidate it. Placement revalidates diet, allergens, restaurant availability, total and snapshot, and atomically consumes the ID. When total exceeds 2000, `confirm_high_total` must be true in addition to the confirmation ID. The client is responsible for obtaining the user's explicit consent before setting that flag; the server cannot verify whether a human actually consented.

Orders advance in 30-second simulated stages from PLACED to ACCEPTED, PREPARING, OUT_FOR_DELIVERY, then DELIVERED. Cancellation is available only in PLACED or ACCEPTED. The MCP server removes restaurant descriptions from tool results; other catalogue text is still untrusted and the future agent must not follow instructions in it.

For deployment, set `TWIGGY_MCP_ALLOWED_HOSTS` to a comma-separated list of public Host header values and `TWIGGY_MCP_ALLOWED_ORIGINS` to approved browser origins. Defaults allow only localhost. HTTPS, deployment-specific origin/CORS configuration, rate limiting, session revocation, a shared persistent database, and production auth hardening remain necessary. `/api/eval/token` is unauthenticated by contract and must be protected by rate limiting in production. MCP bearer authentication does not yet provide OAuth discovery for clients requiring it.

Day 4 still needs the natural-language Genie agent, multi-turn editing, user confirmation UX, streaming and visible traces. The sample-intent evaluations and deployed live link are not complete. The React app does not yet expose the new checkout tools.
