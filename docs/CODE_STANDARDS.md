# Code standards

1. Keep it simple, do not overcomplicate.
2. Declarative, systemised solutions
3. Don't over engineer and justify the need of new files
4. Comments only when necessary.
5. Be concise: a short README and no emojis.
6. IMPORTANT: avoid overly defensive code. Handle exceptions only when necessary.
7. Use uv: ALWAYS `uv run`, NEVER `python3`.
8. TypeScript: strict mode, never `any`.

## Structure

9. One file per feature. A feature's models, storage and routes live together, in that order, so the file reads top to bottom.
10. No new folders. A feature becomes a folder only when its file passes about 300 lines or gets a second kind of storage.
11. Entry points only wire things up: `backend/main.py` builds the app and includes the routers, and `agent/__main__.py` runs the command line. No models, rules or logic there.
12. Shared helpers live in one neutral module (`backend/db.py`, `agent/api.py`), never in another feature's file.
13. Imports go one way: entry point, then features, then shared modules. A feature imports another feature only for a model it needs, such as `Handler` for the sign-off.
14. No side effects on import beyond reading the static data the app is built from. Only the entry point loads `.env`.

## The backend

15. Every write that a check guards is one SQL statement: a guarded `UPDATE ... WHERE status IN (...)`, `INSERT ... ON CONFLICT DO NOTHING` or `UPDATE ... RETURNING`. Never read a status in Python, then write, because sqlite3 takes the write lock only at the first write. Race tests prove it.
16. Workflow rules stay declarative, as in the `MOVES` table.

## The agent

17. The agent reaches the backend only through `agent/api.py`, never by importing `backend/`.
18. Tools sit with their agent, are thin and hold no business rules: the backend enforces them. A tool's name and docstring are part of the prompt.
