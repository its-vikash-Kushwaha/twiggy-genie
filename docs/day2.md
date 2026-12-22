# Day 2 setup and status

From the repository root, install `python -m pip install -r backend/requirements-dev.txt`, then start `python -m uvicorn backend.main:app --reload`. The first startup imports the supplied dataset into `twiggy.db` if the catalogue is missing. Set `TWIGGY_DB_PATH` to choose a different SQLite file. For the UI, run `npm ci` and `npm run dev` inside `frontend`, then visit http://localhost:5173. The API defaults to http://localhost:8000; set `VITE_API_URL` before the frontend build to override it.

Run `python -m unittest discover -s tests -v` and, in frontend, `npm run build`. The API offers signup, login, profile read/update, dataset-backed search, menu and cart endpoints, and the required `/api/eval/token`. Tokens expire after seven days and only a hash is persisted; passwords use salted scrypt. Cart rows are scoped to the authenticated user. Dietary restrictions and closed status are checked on additions and quantity updates.

ETA uses straight-line distance and a four-minute-per-kilometre travel estimate. Users must supply latitude and longitude for ETA filtering; otherwise ETA is unknown. Search price, diet and ETA constraints apply to the same dish. Address geocoding is not yet implemented.

The order preview and placement prototype has been retired pending the Day 3 confirmation design. MCP, agent, order lifecycle, evals, and deployment are not yet implemented. This development authentication is not production-ready: it needs rate limiting, account recovery, session revocation, TLS and a production deployment configuration. Updating a profile does not remove previously added items; future checkout must revalidate the entire cart against the current profile and restaurant state.

The eval token endpoint creates a fresh user without sign-in and should be rate-limited or otherwise controlled in a public deployment. No real test credentials are supplied. The root Node prototype is retained as historical scaffold, not the active application.
