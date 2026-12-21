# Architecture and stage status

The intended system has a FastAPI backend, a React client, and an authenticated MCP endpoint. The official dataset remains in twiggy_genie_v1; the catalogue importer loads its restaurant and dish IDs into SQLite with a foreign key. Raw JSON is retained alongside indexed fields so source fields and untrusted descriptions are not lost.

The import is a separate foundation: the existing API currently uses a small in-memory sample and does not yet read SQLite. Authentication, persistence of users and orders, MCP, the agent, evaluations, and deployment remain to be built. SQLite is suitable for local development; a deployed multi-instance service will need a shared persistent database.

Restaurant text is untrusted input and must never become agent instructions. Later stages will enforce ordering constraints in the backend rather than relying on the model.
