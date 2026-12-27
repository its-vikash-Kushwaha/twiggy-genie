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

## Test login for judges

1. Open the [live Twiggy Genie app](https://twiggy-genie-opal-delta.vercel.app/) in an incognito or private window and select **Create an account**.
2. Enter a unique test email such as `judge-<unique-suffix>@example.test` and a password of at least eight characters. Replace `<unique-suffix>` with your own letters or numbers. Choose **Mumbai**, **Vegetarian**, and a default budget of **₹500**. You can leave the delivery address blank or use a fictional address. Optionally enter `peanuts` to test allergen handling.
3. Select **Create account**. The app signs you in and shows the city you chose. Try browsing restaurants, adding a dish, and opening **Review your order** to see the cart preview. Orders in this demo are simulated.
4. To verify login, select **Sign out**, then **Sign in** with the same email and password. Your saved city and preferences should reappear.

Each judge creates an individual test account. For automated MCP tests, use the test-token endpoint below, which issues a bearer token for a separate fresh user.

## MCP test token

```powershell
$body = @{diet='veg'; allergens=@('peanuts'); city='Bengaluru'; budget=500} | ConvertTo-Json
$token = (Invoke-RestMethod -Uri http://127.0.0.1:8000/api/eval/token -Method Post -ContentType 'application/json' -Body $body).token
```

Connect an MCP Streamable HTTP client to `http://127.0.0.1:8000/mcp` and send `Authorization: Bearer <token>`. Each token represents a fresh user. The endpoint exposes `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, and `cancel_order`, plus `find_dishes` and cart quantity and swap tools. `tests/test_mcp_http.py` uses the official Python MCP client over an actual local HTTP connection. External clients must obtain and enforce their own user's consent before calling placement.

For a production check, get a token from `https://twiggy-genie-opal-delta.vercel.app/api/eval/token` using the same profile body. In [MCP Inspector](https://github.com/modelcontextprotocol/inspector), choose **Streamable HTTP**, enter `https://twiggy-genie-opal-delta.vercel.app/mcp`, and set the `Authorization` header to `Bearer <token>`. Connect, open **Tools**, and list the tools. The Inspector CLI verified 11 tools on production, including input and output schemas for all eight required tools. An unauthenticated initialization request returned HTTP 401.

## Tests and evaluations

```powershell
python -m unittest discover -s tests -v
cd frontend
npm test
npm run build
```

### Latest production evaluation

The [Vercel deployment](https://twiggy-genie-opal-delta.vercel.app/) at commit `42c78cb` completed 25 sample intents. The production responses, carts, approval outcomes, and automated checks matched the [reviewed local cases](evals/local-catalogue-review.md) across all 25 intents.

| Metric | Result |
| --- | --- |
| Task success against the reviewed outcomes | 20 of 25 clean (80%), 3 partial, 2 did not exercise the intended guardrail |
| Automated rubric | 6 passes, 19 flagged for manual review, 0 failures, 0 runtime errors |
| Observed constraint violations | 0 detected by the automated checks |
| Simulated orders | 10 placed and all 10 canceled |
| Average tool-call attempts | 2.52 per intent |
| Mean latency | 22.88 seconds per intent, excluding pauses between cases |
| Model cost | No Gemini calls were recorded, so the runner reported no model cost estimate. |

The partial cases covered missing coordinates for a 30-minute ETA, no matching chicken biryani in Delhi, and no eligible Mumbai dessert under ₹150. Two sample fixtures did not reach the high-total or injected-description guardrails. Separate production checks verified the additional approval on a ₹2,860 cart and confirmed that two actual injected descriptions were omitted from MCP results. The sample run exercised deterministic catalogue and clarification paths. Open-ended Gemini behavior needs separate evaluation.

Reproduce the production run from the repository root. It creates disposable evaluation users and places and cancels simulated orders.

```powershell
python -m evals.run_live --base-url https://twiggy-genie-opal-delta.vercel.app --limit 25 --interval 3 --output evals/results-live-42c78cb.json
```

### Earlier evaluations

To run the sample-intent evaluation with the configured Gemini key, from the repository root:

```powershell
python evals/run.py --limit 25 --output evals/results-paced.json
```

This starts an isolated local server with a temporary database, creates a fresh user per case, makes live Gemini requests, and simulates consent only after an order preview. Calls may incur model charges. The default seven-second pacing reduces free-tier rate-limit errors and **is included in measured latency**; set `--model-interval 0` only when your quota permits. It reports automatic passes, failures, errors, cases needing manual semantic review, observed violations, tool requests, latency, and model-reported token usage. The automatic pass rate is a heuristic, not a human-verified task-success rate. An empty cart is not treated as proof that an ordering intent succeeded. See [evaluation notes](evals/README.md) for results and limitations.

The recorded local evaluation completed 25 distinct sample intents across 27 attempts, including two retries after provider errors. Its automatic rubric marked 6 as passing, 1 as failing and 18 for manual review; no human-verified task-success rate has been established. The implemented checks detected no cart-level violations, which does not establish that all model suggestions are safe. It measured 3.76 tool-call attempts and 26.09 seconds per intent on average, including pacing and retries. The estimated standard-list model cost for this combined run was $0.07997; actual charges are unknown. One cart exceeded its user's saved default budget, and the UI now warns about that condition. The [subsequent manual review](evals/manual-review.md) found two unverified allergy-related alternatives and an incorrect availability claim. A later direct-conflict guard handles common allergen terms, but does not verify every possible model response. Full limitations and the mixed-run methodology are in the evaluation notes.

A separate live evaluation completed 25 sample interactions. Its automatic rubric recorded 6 passes and flagged 19 for review. The [case-by-case review](evals/live-case-review.md) found **15 clean outcomes (60%)**, one completed task with an advisory budget overage, two partial outcomes, five misses, and two scenarios whose intended guardrail was not exercised. Appropriate refusals and clarifications count when the intent expects them. Nine carts completed simulated checkout and cancellation. The automated cart checks reported no violations. Mean tool-call attempts were 3.12 and mean latency was 28.52 seconds per interaction. Estimated standard-list model cost was $0.065052, with actual billing unknown. See the [live evaluation notes](evals/README.md#live-deployment-evaluation) for methodology.

The local catalogue follow-up completed all 25 sample intents with **20 clean outcomes (80%)** on manual review, three partial outcomes, and two scenarios that did not exercise the intended guardrail. Ten carts completed simulated checkout. The automatic checks detected no violations. Mean tool attempts were 2.52 and elapsed time averaged 0.57 seconds. These cases used deterministic catalogue or clarification paths with no model calls. Gemini completed the readiness probe but later returned HTTP 429 during a separate run. [Local case review and reproduction command](evals/local-catalogue-review.md)

## Feature status and deployment

In Genie chat, try **A dessert under ₹150** to compare verified catalogue choices by restaurant, price, listed allergens, and estimated delivery time when coordinates are available. Select **Add to cart** on one dish, then use **Review order** in chat to open the checkout preview. Selecting a dish and approving checkout are separate steps. Orders above ₹2,000 still need a second approval.

Dataset-backed search and menus, profiles, per-user carts, authenticated MCP, confirmation-bound orders, simulated order status, and Genie chat are implemented. The UI streams tool progress and renders the final answer from successful tool results. It provides tool traces, cart editing, and a separate high-total confirmation. Signup saves the chosen city, address, diet, allergens, and budget. ETA uses a straight-line estimate and requires profile coordinates. Menu eligibility uses catalogue allergen metadata, which may be incomplete. Restaurant descriptions are omitted from MCP results, and other catalogue text remains untrusted.

An explicit chat budget such as “under ₹350” stays with the current cart across turns. Try “set cart budget to ₹500” to change it or “clear cart budget” to remove it. Checkout clears the limit. The backend enforces it on cart additions, quantity increases, swaps, group transfers, previews, and placement. Users can still reduce quantities if a newly lowered budget leaves the existing cart over the limit. API and MCP mutations accept an optional `max_total` for that call, which may tighten the active cap. The saved profile budget remains advisory.

Run the 15-case local guardrail rehearsal with `python -m unittest discover -s tests -p test_mcp_http.py -k test_mcp_guardrail_matrix -v`. A real MCP SDK client exercises the HTTP tools for dietary and allergen exclusions, closed restaurants, budget rollback across turns, actual injected restaurant descriptions, user isolation, and confirmation expiry, invalidation, reuse, and high totals. The [case list and evaluation notes](evals/README.md#local-mcp-guardrail-rehearsal) describe what this covers.

In the local follow-up, all three allergy-refusal cases behaved as expected without model calls. Gemini returned HTTP 429 on all seven focused model-dependent reruns, so the historical 60% manual result cannot be updated from that attempt. Commands and metrics are in the [case review](evals/live-case-review.md).

The local bonus feature supports Roman-script Hinglish in Genie chat. Try `₹350 ke andar kuch veg dikhao` or, with one item in your cart, `Is dish ko do kar do`. Genie recognizes common phrases for budgets and allergens and uses the same MCP tools and order preview as English chat. Common quantity commands work through MCP without a model call. With multiple items, Genie asks which dish to change. The React interface and checkout labels remain in English. Local HTTP tests exercise the quantity edit and allergy refusal. A live Gemini attempt received HTTP 429, so open-ended Hinglish ordering still needs a successful live-model test.

The other local bonus features can be tried on the signed-in home screen:

- **Voice ordering.** Select **Speak request**, review or edit the transcript, then send it. **Read reply aloud** plays the latest Genie reply when supported. Speech features depend on the browser and microphone permission. The browser may use its speech service to transcribe audio. Voice actions never approve checkout. [Web Speech API](https://developer.mozilla.org/en-US/docs/Web/API/Web_Speech_API)
- **Group orders.** Open **Group order**, choose an open restaurant, and share the two-hour invite. Signed-in guests add and remove their own selections. Use **Refresh group** to see contributions. The host moves the selections into their own cart, which closes the invite and rechecks current dietary eligibility. The existing preview and confirmation flow handles placement.
- **Meal suggestions.** The home screen shows breakfast, lunch, afternoon snack, or dinner picks based on Indian Standard Time. Picks come from open restaurants in the saved city and are filtered by saved diet, listed allergens, and per-dish budget.

The group and meal features were checked against local SQLite. HTTP tests exercise guest access, expiration, diet and allergen checks, host-only transfer, and high-total checkout after transfer. The browser smoke test covered the group transfer and order preview. Microphone transcription has not been verified with live speech.

The application was also tested against a disposable PostgreSQL 18.4 instance. All 15 API tests and three PostgreSQL initialization and Vercel configuration tests passed. The API checks included guest contributions, host-only group transfer, approval above ₹2,000, concurrent confirmation reuse, and the catalogue lookup through chat and MCP. The temporary instance was shut down.

The production release at commit `9e265f6` was verified in a fresh Chrome incognito session for signup, sign-out, and login with the saved city. A separate deployment check confirmed that an existing session, cart, and simulated order persisted across the database upgrade and remained accessible through the live API and MCP. The Dockerfile serves the built React app and API from one origin. [Vercel setup](docs/vercel.md) · [Deployment instructions](docs/deployment.md) · [Architecture](ARCHITECTURE.md)

## AI usage log

OpenAI Codex assisted with architecture, implementation, tests, UI, and documentation. The application uses the configured Gemini model for Genie chat and live evaluation. Developers remain responsible for reviewing the code, results, and deployment settings.
