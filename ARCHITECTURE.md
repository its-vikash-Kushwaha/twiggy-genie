# Architecture

```mermaid
flowchart LR
  U[React or external MCP client] --> A[FastAPI / MCP endpoint]
  A --> B[Shared auth, catalogue, cart and order modules]
  B --> D[(SQLite locally or PostgreSQL on Vercel)]
  U --> G[Genie streaming chat]
  G --> M[Gemini tool calling]
  G --> A
```

The supplied dataset seeds the catalogue using stable restaurant and dish identifiers. Users, hashed session tokens, carts, confirmations, orders, and chat state share the database. Both database engines use [the same commerce migrations](backend/migrations.py). At startup, the backend applies pending versions and records them in `schema_migrations` within the same write transaction. Existing installations gain the migration records and indexes without rewriting their data. An order preview binds a short-lived confirmation to a user and cart snapshot. Placement revalidates eligibility and atomically consumes the confirmation. [Module responsibilities and transaction boundaries](docs/architecture.md)

The web chat requests interactive dish choices. Genie sends structured cards from authenticated catalogue lookups and stores the offered dishes against the user for five minutes. The selection endpoint consumes the choice and adds the dish in one transaction through the shared cart rules. Checkout uses its own cart preview and approval flow.
