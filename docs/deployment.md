# Deployment

The [live app](https://twiggy-genie-opal-delta.vercel.app/) runs on Vercel with Supabase PostgreSQL. [Vercel setup](vercel.md) documents the production services and verification steps. The Dockerfile is an optional way to run the React build and FastAPI together.

For an environment with Docker, build from the repository root with `docker build -t twiggy-genie .`. Provide the Gemini key through the host's secret manager, mount persistent writable storage at `/data`, and expose container port 8000 through HTTPS. Genie calls the authenticated MCP endpoint through an in-process ASGI transport. Set `TWIGGY_MCP_ALLOWED_HOSTS` to include the actual public Host header; set `TWIGGY_MCP_ALLOWED_ORIGINS` to explicitly approved browser origins. Never place a key in the image, Git history, or a public URL.

The React production build defaults to the current origin; for a separate frontend/API deployment, supply `VITE_API_URL` at build time and configure the API's CORS allowlist accordingly. The current CORS allowlist only permits local Vite origins, so same-origin hosting is the supported default.

SQLite requires durable storage and a single instance for predictable behavior; a shared production database and coordinated locking are needed before scaling. The built-in request limiter is per-process and per source IP, not a distributed security boundary: configure an ingress-level shared limiter, particularly for the unauthenticated evaluation-token endpoint. Add production account recovery and revocation, abuse monitoring, TLS, trusted proxy configuration, backup/restore, a retention policy for chat history, and a review of authentication and cross-origin settings. Multiple users behind one reverse proxy may otherwise share one rate-limit bucket.

The production release at `9e265f6` passed incognito signup and login, authenticated MCP tool discovery, and a before-and-after check of an existing test session, cart, and order. See the [README](../README.md#latest-production-evaluation) for the sample-intent evaluation and separate live guardrail checks.
