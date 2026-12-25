# Architecture

```mermaid
flowchart LR
  U[React or external MCP client] --> A[FastAPI / MCP endpoint]
  A --> B[Shared auth, catalogue, cart and order modules]
  B --> D[(SQLite catalogue and user data)]
  U --> G[Genie streaming chat]
  G --> M[Gemini tool calling]
  G --> A
```

The schema, module responsibilities, transaction boundaries, and production trade-offs are described in [docs/architecture.md](docs/architecture.md). The supplied dataset seeds SQLite using stable restaurant and dish identifiers; users, hashed session tokens, carts, confirmations, orders, and chat state share that database. An order preview binds a short-lived confirmation to a user and cart snapshot. Placement revalidates eligibility and atomically consumes the confirmation.
