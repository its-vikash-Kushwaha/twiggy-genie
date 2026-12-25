# Twiggy Genie

Twiggy Genie is a Python/FastAPI food-commerce API, an authenticated Streamable HTTP MCP server, and a React chat client. The catalogue is imported from the provided 120-restaurant, 3,000-dish dataset. Genie uses Gemini tool calling against the same MCP tools used by external clients.

## Local setup

Requires Python 3.10+ and Node.js 20.19+ or 22+. From the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend/requirements-dev.txt
$env:GEMINI_API_KEY = '<your key>'
python -m uvicorn backend.main:app --reload
```

In a second terminal:

```powershell
cd frontend
npm ci
npm run dev
```

Open the Vite URL shown in the terminal. The first API startup imports the bundled dataset into `twiggy.db`; `TWIGGY_DB_PATH` changes the SQLite path. The app can create a new account; no real credentials or seeded test accounts are supplied. See [.env.example](.env.example) for configuration names. Export variables in the process environment; the application does not automatically read that file.

## MCP test token

```powershell
$body = @{diet='veg'; allergens=@('peanuts'); city='Bengaluru'; budget=500} | ConvertTo-Json
$token = (Invoke-RestMethod -Uri http://127.0.0.1:8000/api/eval/token -Method Post -ContentType 'application/json' -Body $body).token
```

Connect an MCP Streamable HTTP client to `http://127.0.0.1:8000/mcp` and send `Authorization: Bearer <token>`. Each token represents a fresh user. The endpoint exposes `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, and `cancel_order`, plus cart quantity and swap tools. `tests/test_mcp_http.py` uses the official Python MCP client over an actual local HTTP connection. External clients must obtain and enforce their own user's consent before calling placement.

## Tests and evaluations

```powershell
python -m unittest discover -s tests -v
cd frontend
npm test
npm run build
```

To run the sample-intent evaluation with the configured Gemini key, from the repository root:

```powershell
python evals/run.py --limit 25 --output evals/results-paced.json
```

This starts an isolated local server with a temporary database, creates a fresh user per case, makes live Gemini requests, and simulates consent only after an order preview. Calls may incur model charges. The default seven-second pacing reduces free-tier rate-limit errors and **is included in measured latency**; set `--model-interval 0` only when your quota permits. It reports automatic passes, failures, errors, cases needing manual semantic review, observed violations, tool requests, latency, and model-reported token usage. The automatic pass rate is a heuristic, not a human-verified task-success rate. An empty cart is not treated as proof that an ordering intent succeeded. See [evaluation notes](evals/README.md) for results and limitations.

The recorded local evaluation completed 25 distinct sample intents across 27 attempts, including two retries after provider errors. Its automatic rubric marked 6 as passing, 1 as failing and 18 for manual review; no human-verified task-success rate has been established. The implemented checks detected no cart-level violations, which does not establish that all model suggestions are safe. It measured 3.76 tool-call attempts and 26.09 seconds per intent on average, including pacing and retries. The estimated standard-list model cost for this combined run was $0.07997; actual charges are unknown. One cart exceeded its user's saved default budget, and the UI now warns about that condition. The [subsequent manual review](evals/manual-review.md) found two unverified allergy-related alternatives and an incorrect availability claim. A later direct-conflict guard handles common allergen terms, but does not verify every possible model response. Full limitations and the mixed-run methodology are in the evaluation notes.

A separate live evaluation completed 25 sample interactions: 6 automatic heuristic passes and 19 requiring semantic review, with no cart-level violations detected by its checks. Nine carts completed simulated checkout and cancellation. Average latency was 28.52 seconds and the estimated standard-list model cost was $0.065052; actual billing is unknown. See the [live evaluation notes](evals/README.md#live-deployment-evaluation) for limitations and subsequent fixes.

## Feature status and deployment

Dataset-backed search and menus, profiles, per-user carts, authenticated MCP, confirmation-bound orders, simulated order status, and Genie chat are implemented. Tool progress streams to the UI; the final answer is rendered from successful tool results after the model turn rather than streamed as model prose. The UI provides tool traces, cart editing, and a separate high-total confirmation. Menu options are checked against the saved profile, but may not match every request-specific constraint; listed allergen data does not guarantee ingredients or absence of cross-contact. ETA uses a straight-line estimate and requires profile coordinates; it does not geocode addresses. Restaurant descriptions are omitted from MCP results, but other catalogue text remains untrusted. Semantic evaluation, shared production rate limiting, secret management, and a verified public deployment remain open.

The included Dockerfile serves the built React app and API from one origin. A separate Vercel Services configuration and optional hosted PostgreSQL support are prepared; the live Vercel/Supabase deployment has not been verified. See [Vercel setup](docs/vercel.md), [deployment instructions](docs/deployment.md), [architecture](ARCHITECTURE.md), and [Day 4 notes](docs/day4.md). Do not deploy with real users until the production limitations in those documents have been addressed.

## AI usage log

OpenAI Codex assisted with architecture, implementation, tests, UI, and documentation. The application uses the configured Gemini model for Genie chat and live evaluation. Developers remain responsible for reviewing the code, results, and deployment settings.
