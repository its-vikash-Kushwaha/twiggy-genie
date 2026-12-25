# Twiggy Genie

> Day 4: Python/FastAPI and React are the selected stack. See [docs/day4.md](docs/day4.md) for Genie setup and current limitations, and [docs/day3.md](docs/day3.md) for MCP. The instructions below describe the preserved legacy Node prototype.

Run `npm install` then `npm start`; open `http://localhost:3000`.

The test contract is `POST /api/eval/token` with `{diet, allergens, city, budget}`. Use the returned bearer token with the API. The UI uses the same authenticated commerce APIs and enforces diet/allergen eligibility server-side, with preview tokens required before placement.

## API

`GET /api/restaurants`, `GET /api/restaurants/:id/menu`, `GET /api/cart`, `POST /api/cart`, `POST /api/order/preview`, `POST /api/order/place`, and `GET /api/orders/:id`.

## Status

This starter is intentionally dependency-light and includes an in-memory seed catalogue for local evaluation. Production deployment should move users, carts, confirmations, and orders to a database and expose the MCP SDK's Streamable HTTP transport at `/mcp`.
