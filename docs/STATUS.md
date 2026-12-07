# Status

The pilot from `docs/PLAN.md` is built. The harness from `docs/PLAN_HARNESS.md` is in progress: Phases 1 (the backend) and 2 (the claim agent) are done.

## Built

- `backend/`: FastAPI and SQLite, every route under `/api/v1`. The database (`backend/undercover.db`, or the path in `UNDERCOVER_DB`) is seeded from `data/` on first start, and never from `data/evals/`.
  - Reads: `health`, `list_claims`, `get_claim`, `get_policy`, `get_claim_history` (earlier claims only, no contact details), `list_sections` and `read_section` (the policy wording and the claims manual, one numbered section at a time), `get_agent_instructions` (`queue` and `claim`, from `backend/instructions/`) and `list_handlers`.
  - Runs of the queue: `start_run` (with a cap; it stops any run that never finished and puts its in-progress claims back to waiting), `get_latest_run`, `record_todos` (replaces the run's to-do list) and `finish_run` (with a summary).
  - `release_claim` puts back a claim that failed: to waiting the first time, to needs handler (left for a handler) the second.
  - The workflow: `start_claim`, `record_step`, `list_steps`, `record_decision`, `pay_claim` and `sign_off`. The statuses (waiting, in progress, waiting for sign-off, decided) move through the `MOVES` table in `backend/db.py`.
  - A payment over $1,000.00 is refused until a handler signs off, and the sign-off makes the payment. Repeating a request with the same input returns the same result, and a claim is never paid twice.
- `agent/`: the UnderCover Agent, LangChain's `create_agent` on OpenRouter (`deepseek/deepseek-v4.1-flash` with low reasoning, or `MODEL_NAME`). It reaches everything through the API. The claim agent's tools are `get_claim`, `get_policy`, `get_claim_history`, `list_sections`, `read_section`, `record_decision` and `pay_claim`; it reads only the sections of the wording and the manual it needs. `run(claim_id, thread_id)` records every tool call, tool result and reply as a step, with `ModelRetryMiddleware` for provider errors and a limit of 30 model calls. `work_claim_once(claim_id)` runs a claim on a fresh thread and, if it fails before a decision, records an `error` step and releases the claim.
- `dashboard/`: React in design A, "Quiet Ledger" (see `docs/BRAND.md`), light and dark with a toggle that remembers the choice, refreshing every two seconds.
  - The queue: a card for the payouts waiting for sign-off, a card with a square per claim and a filter per stage, a card with the decisions so far, and the claims list with search, filters and rows that open in place.
  - The claim page: the claim and its facts, the agent's decision with the payout's share of the claim, the story, line items and documents as panels, the payment with a sign-off for payouts over $1,000.00, the policy and earlier claims, and the agent's trace with a drawer for every call and answer.
  - The agent's instructions, read only.
- `e2e/`: Playwright tests of the queue, a claim page, the instructions and the sign-off flow. They run their own backend (port 8001) and dashboard (port 5199) on `e2e/undercover-e2e.db`, reseeded each run, so they never touch the development database.

## Run it

- `npm run dev`: the backend on port 8000 and the dashboard on http://localhost:5173
- `uv run -m agent`: the agent works every waiting claim, one line each; `uv run -m agent CLM-1001 CLM-1003` works just those. It calls the model, so it costs a little, or nothing with `MODEL_NAME=openrouter/free`
- `uv run -m backend.seed`: reset the database from `data/`, putting every claim back to waiting
- `npm run check`: every check, including the Playwright tests

## Known limits

- A run that fails partway leaves its claim in progress until the next `uv run -m backend.seed`.
- The agent's accuracy hasn't been scored against `data/evals/` yet.
