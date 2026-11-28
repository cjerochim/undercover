# Status

The pilot from `docs/PLAN.md` is built: all six phases are done.

## Built

- `backend/`: FastAPI and SQLite, every route under `/api/v1`. The database (`backend/undercover.db`, or the path in `UNDERCOVER_DB`) is seeded from `data/` on first start, and never from `data/evals/`.
  - Reads: `health`, `list_claims`, `get_claim`, `get_policy`, `get_claim_history` (earlier claims only, no contact details), `get_policy_wording`, `get_agent_instructions` and `list_handlers`.
  - The workflow: `start_claim`, `record_step`, `list_steps`, `record_decision`, `pay_claim` and `sign_off`. The statuses (waiting, in progress, waiting for sign-off, decided) move through the `MOVES` table in `backend/db.py`.
  - A payment over $1,000.00 is refused until a handler signs off, and the sign-off makes the payment. Repeating a request with the same input returns the same result, and a claim is never paid twice.
- `agent/`: the UnderCover Agent, LangChain's `create_agent` on OpenRouter (`openai/gpt-6-luna` with low reasoning, or `MODEL_NAME`). It reaches everything through the API. Its tools are `get_claim`, `get_policy`, `get_claim_history`, `get_policy_wording`, `record_decision` and `pay_claim`; the policy and history tools take the claim id. `run(claim_id, thread_id)` fetches its instructions from the API (`backend/agent_instructions.md`) and records every tool call, tool result and reply as a step as it happens.
- `dashboard/`: React in the UnderCover brand, light and dark, refreshing every two seconds.
  - The queue: a tile per status that filters the table, and a row per claim.
  - The claim page: the claim in full, the policy and earlier claims, the decision and its reasons, the payment with a sign-off form for payouts over $1,000.00, and the agent's steps.
  - The agent's instructions, read only.
- `e2e/`: Playwright tests of the queue, a claim page, the instructions and the sign-off flow. They run their own backend (port 8001) and dashboard (port 5174) on `e2e/undercover-e2e.db`, reseeded each run, so they never touch the development database.

## Run it

- `npm run dev`: the backend on port 8000 and the dashboard on http://localhost:5173
- `uv run -m agent`: the agent works every waiting claim, one line each; `uv run -m agent CLM-1001 CLM-1003` works just those. It calls the model, so it costs a little, or nothing with `MODEL_NAME=openrouter/free`
- `uv run -m backend.seed`: reset the database from `data/`, putting every claim back to waiting
- `npm run check`: every check, including the Playwright tests

## Known limits

- A run that fails partway leaves its claim in progress until the next `uv run -m backend.seed`.
- The agent's accuracy hasn't been scored against `data/evals/` yet.
