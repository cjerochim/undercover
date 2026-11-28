# Status

The pilot is being built from `docs/PLAN.md`. Phases 1 and 2 of 6 are done.

## Built

- `backend/`: FastAPI and SQLite, every route under `/api/v1`. The database (`backend/undercover.db`, or the path in `UNDERCOVER_DB`) is seeded from `data/` on first start. The read operations: `health`, `list_claims`, `get_claim`, `get_policy`, `get_claim_history`, `get_policy_wording` and `list_handlers`. The workflow: `start_claim`, `record_step`, `list_steps`, `record_decision`, `pay_claim` and `sign_off`, with the statuses in `backend/db.py`'s `MOVES`. A payment over $1,000.00 is refused until a handler signs off, and repeating a request with the same input returns the same result.
- `agent/`: still the hello-world skeleton, `run(claim_id, thread_id)` with one tool that calls the health route.
- `dashboard/`: still one page that shows whether the backend is up.
- `e2e/`: one test of that page.

## Run it

- `npm run dev`: the backend on port 8000 and the dashboard on http://localhost:5173
- `uv run -m backend.seed`: reset the database from `data/`
- `npm run check`: every check
