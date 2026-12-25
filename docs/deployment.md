# Deployment preparation

No live deployment has been performed or verified. The environment had no usable AWS credentials when last checked, and no hosting provider or spending limit has been selected. The Dockerfile is a deployment starting point, not a tested or production-ready deployment.

For an environment with Docker, build from the repository root with `docker build -t twiggy-genie .`. Provide the Gemini key through the host's secret manager, mount persistent writable storage at `/data`, expose container port 8000 through HTTPS, and keep `TWIGGY_MCP_INTERNAL_URL` pointed at the internal endpoint. Set `TWIGGY_MCP_ALLOWED_HOSTS` to include both the actual public Host header and `127.0.0.1:*`; set `TWIGGY_MCP_ALLOWED_ORIGINS` to explicitly approved browser origins. Never place a key in the image, Git history, or a public URL.

The React production build defaults to the current origin; for a separate frontend/API deployment, supply `VITE_API_URL` at build time and configure the API's CORS allowlist accordingly. The current CORS allowlist only permits local Vite origins, so same-origin hosting is the supported default.

SQLite requires durable storage and a single instance for predictable behavior; a shared production database and coordinated locking are needed before scaling. The built-in request limiter is per-process and per source IP, not a distributed security boundary: configure an ingress-level shared limiter, particularly for the unauthenticated evaluation-token endpoint. Add production account recovery and revocation, abuse monitoring, TLS, trusted proxy configuration, backup/restore, a retention policy for chat history, and a review of authentication and cross-origin settings. Multiple users behind one reverse proxy may otherwise share one rate-limit bucket.

Before submitting a live link, verify signup, login, MCP bearer authentication, cart isolation, diet/allergen and closed-restaurant enforcement, preview and both confirmation steps in an incognito browser and a real remote MCP client. Verify persistence across restart. These checks cannot be represented as passed until a deployment actually exists.
