# Status

The pilot is being built from `docs/PLAN.md`. Phases 1 to 5 of 6 are done.

## Built

- `backend/`: FastAPI and SQLite, every route under `/api/v1`. The database (`backend/undercover.db`, or the path in `UNDERCOVER_DB`) is seeded from `data/` on first start. The read operations: `health`, `list_claims`, `get_claim`, `get_policy`, `get_claim_history`, `get_policy_wording` and `list_handlers`. The workflow: `start_claim`, `record_step`, `list_steps`, `record_decision`, `pay_claim` and `sign_off`, with the statuses in `backend/db.py`'s `MOVES`. A payment over $1,000.00 is refused until a handler signs off, and repeating a request with the same input returns the same result.
- `agent/`: the UnderCover Agent, LangChain's `create_agent` on OpenRouter (`openai/gpt-6-luna`, or `MODEL_NAME`). Its tools call the API, and `get_policy` and `get_claim_history` take the claim id: `get_claim`, `get_policy`, `get_claim_history`, `get_policy_wording`, `record_decision` and `pay_claim`. `run(claim_id, thread_id)` fetches its instructions from the API (`backend/agent_instructions.md`) and records every tool call, tool result and reply as a step.
- `uv run -m agent` works every waiting claim; `uv run -m agent CLM-1001 CLM-1003` works the ones named. Each prints one line, such as `CLM-1001 decided: approve $420.00`.
- `dashboard/`: React in the UnderCover brand, light and dark. The queue (a tile per status that filters the table, and a row per claim), the agent's instructions (read only), and the claim page: the claim in full, the policy and earlier claims, the agent's decision and reasons, the payment with a sign-off form for payouts over $1,000.00, and the agent's steps as they happen. Pages refresh every two seconds; the header shows whether the backend is up.
- `e2e/`: one test of the queue.

## Run it

- `npm run dev`: the backend on port 8000 and the dashboard on http://localhost:5173
- `uv run -m agent`: the agent works the queue (calls the model, so it costs a little)
- `uv run -m backend.seed`: reset the database from `data/`
- `npm run check`: every check
