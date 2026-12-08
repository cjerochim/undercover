# Human review: the harness build

Feedback on the code after the harness build, for a refactor. Nothing here changes what the product does.

## The problem

- `backend/main.py` (618 lines) holds about 30 Pydantic models, the SQL, the business rules and all 20 routes.
- `agent/main.py` mixes the HTTP client, the LLM, the middleware, the claim agent's tools and its runner. `agent/queue_agent.py` imports the HTTP helpers from the claim agent's file.
- `agent/main.py` loads `.env` on import.

## The aim

Simple, declarative, maintainable and readable, with no more files than that needs. The next build (Durable) replaces the storage and the claim agent, so this refactor stays minimal.

- **One file per feature.** A feature's models, storage and routes live together, in that order, and read top to bottom.
- **No new folders.** A feature becomes a folder only when its file passes about 300 lines.
- **Shared code in one neutral place**, so no feature imports another feature's file for a helper.
- **No side effects on import**, beyond reading the static data the app is built from.

## Backend

```
backend/
  main.py      # the app, health, include the routers; backend.main:app stays
  db.py        # connection, schema, MOVES, and the shared helpers: Db, record, now, money, status_of, move
  seed.py      # unchanged
  claims.py    # models, storage, routes: the queue, a claim, steps, decision, payment, sign-off, release
  runs.py      # models, storage, routes: runs and their to-do lists
  records.py   # models, routes: policies, claim history, handlers, document sections, agent instructions
```

- Three files become six.
- `MOVES` stays declarative in `db.py`, next to `move()`.
- `claims.py` imports `Handler` from `records.py` for the sign-off. No other feature imports another.
- The unused `Text` model goes.

| File | Routes | Called by |
|---|---|---|
| `claims.py` | `list_claims`, `get_claim` | dashboard and agent |
| `claims.py` | `list_steps`, `sign_off` | dashboard |
| `claims.py` | `start_claim`, `record_step`, `record_decision`, `pay_claim`, `release_claim` | agent |
| `records.py` | `get_policy`, `get_claim_history`, `get_agent_instructions` | dashboard and agent |
| `records.py` | `list_handlers` | dashboard |
| `records.py` | `list_sections`, `read_section` | agent |
| `runs.py` | `get_latest_run` | dashboard and agent |
| `runs.py` | `start_run`, `record_todos`, `finish_run` | agent |

## Agent

```
agent/
  __main__.py      # the command line; loads .env
  api.py           # backend, answer, get, post, text: the one place tests patch
  claim_agent.py   # today's main.py without the HTTP helpers: tools, LLM, run, work_claim_once
  queue_agent.py   # unchanged apart from its imports
```

- Two files become three. `agent/main.py` goes.
- Tools stay with their agent and call `get`/`post`. They hold no business rules; the backend enforces sign-off, idempotency and statuses.
- The agent never imports `backend/`.

## Dashboard

No change.

## Rules for the refactor

- No change in behavior: the API, its routes and `operation_id`s, and the dashboard stay the same. `npm run check` stays green.
- Every write that a check guards stays one SQL statement (`move()`'s guarded `UPDATE`, `ON CONFLICT DO NOTHING`, `UPDATE ... RETURNING`), because Python's sqlite3 takes the write lock only at the first write. `test_racing_payments_pay_once` must still pass.
- Tests keep their files; only their imports and patch targets change.
- `docs/STATUS.md` describes the new layout when it's done.

## A bug to fix first, on its own

`record_decision` isn't idempotent under a race. Two identical requests can both read "no decision" (`backend/main.py:498`). The second then finds the claim decided and gets a 409, not the same result, which breaks the promise in `docs/STATUS.md`. Fix it with a race test like `test_racing_payments_pay_once`, as its own change before the refactor.

## Deferred

| Item | Why not now | When |
|---|---|---|
| Settings declared at the entry point and passed through | The backend has one variable, `UNDERCOVER_DB`, and the tests rely on `db.path()` reading it per call for a fresh database each test. The agent reads `MODEL_NAME` and `OPENROUTER_API_KEY` in one function, and stub tests run without a key | When the Durable build adds `DATABASE_URL` |
| `agent/routes.py`, a function per backend route | The tools already map one-to-one to the routes, so it would be a second function with the same name | If the tools stop matching the routes |
| `claim_rules.py` for pure rules | `MOVES` is already declarative, and the other rules are one-line comparisons tested through the API | If the rules grow |
| Storage in its own file per feature | The Durable build replaces the storage | That build |
| Named route functions in the dashboard | `usePolling` is keyed on the path string, and the dashboard wasn't part of the problem | If the dashboard's calls grow |
