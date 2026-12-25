# Architecture and stage status

The intended system has a FastAPI backend, a React client, and an authenticated MCP endpoint. The official dataset remains in twiggy_genie_v1; the catalogue importer loads its restaurant and dish IDs into SQLite with a foreign key. Raw JSON is retained alongside indexed fields so source fields and untrusted descriptions are not lost.

The API reads the SQLite catalogue and persists users, hashed sessions, profiles, per-user carts, confirmations and orders. The Python MCP SDK exposes the same commerce functions over stateless Streamable HTTP. Genie uses Gemini tool calling through an authenticated MCP client; its responses and tool traces stream to React over SSE. The client can call cart tools but cannot call place_order: explicit approval uses a separate server-side flow. Full evaluations and deployment remain to be built. SQLite is suitable for local development; a deployed multi-instance service will need a shared persistent database.

Backend modules separate configuration (`config.py`), SQLite setup (`database.py`), request schemas (`schemas.py`), accounts (`auth.py`), restaurant/menu queries (`catalog.py`), carts (`carts.py`), and order confirmation/lifecycle (`orders.py`). `main.py` assembles the HTTP routes and lifecycle. `mcp_server.py` calls the same catalogue, cart and order operations as the HTTP routes; `genie.py` connects to those MCP tools. The existing SQLite table definitions and stored data remain compatible.

An order preview validates the current profile and menu state and stores a snapshot tied to the authenticated user with a five-minute expiry. Cart and profile updates invalidate previews. Placement obtains a SQLite write lock, repeats validation, checks the snapshot and high-total confirmation, creates the order, clears the cart and consumes the confirmation in one transaction. Replays and concurrent duplicates cannot create a second order.

Restaurant text is untrusted input and must never become agent instructions. Later stages will enforce ordering constraints in the backend rather than relying on the model.
