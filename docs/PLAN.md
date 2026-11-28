# Plan: the claims pilot

The pilot from `docs/SPEC.md`: a backend that holds UnderCover's records and enforces the payment rule, the UnderCover Agent that decides claims through the backend's API, and a dashboard where the handlers watch the queue, read each decision, follow the agent step by step and sign off large payouts.

Six phases, each building on the last: the records, the claim workflow, the agent, then the dashboard in two parts, and finally the end-to-end tests and hand-over.

## Design choices

- **The backend owns everything.** The agent reaches claims, policies, the wording and its own instructions only through the API, so the backend is the one place that enforces the rules. The agent never imports the backend or reads `data/`, and nothing reads `data/evals/`.
- **The API is versioned under `/api/v1`.** The backend mounts every route on one router with the prefix `/api/v1`, and the agent and the dashboard each name that base path once. A breaking change later gets `/api/v2` alongside, so a client that hasn't moved keeps working.
- **The payment rule lives in `pay_claim`, not in the prompt.** Any payment over the approval limit in `data/company.json` ($1,000.00) is refused with a 409 until a handler signs off, whoever calls it. The agent is told to pay every claim it approves, so the guard is exercised on every large claim. A handler's sign-off makes the payment.
- **Repeating a request is safe.** A claim has at most one decision and one payment, so the claim id is the idempotency key. Repeating `start_claim`, `record_decision`, `pay_claim` or `sign_off` with the same input returns the same result with a 200 and changes nothing; a different input after the fact is a 409. The claim id is the primary key of `decisions` and `payments`, and each write is an insert that does nothing on conflict followed by a read, so two requests that race (the agent paying while a handler signs off, or a double click) can't pay twice. There's no idempotency-key header: the natural key is enough, and an optional header would break the no-optional-inputs rule. `record_step` is an append-only log, so a repeated step is simply recorded twice.
- **Statuses move through one declarative table.** Each workflow operation lists the status it needs and the status it leaves, in a single mapping, so the rules are read in one place and every refusal comes from the same check (code standard 2).
- **SQLite through the standard library.** `sqlite3` is enough for a pilot with three users; no ORM. The seed records (claims, policies, customers, plans, handlers) are stored as JSON documents keyed by their id, and the workflow (decisions, payments, steps) gets ordinary columns.
- **Live steps by polling.** The agent's runner streams the agent and posts each tool call, tool result and reply to the backend as it happens. The dashboard polls every two seconds. Polling is simpler than server-sent events and fast enough for a human watching.
- **The agent runs from the command line.** `uv run -m agent` works the queue. The spec doesn't ask for a button on the dashboard, and keeping it off means the backend never calls a model.
- **No router library.** Three pages need only hash routes (`#/`, `#/claims/CLM-1001`, `#/instructions`) and plain links.
- **End-to-end tests get their own servers and database**, so `npm run check` never wipes the claims you've had the agent decide in development.

## Statuses

| Status | Label | Color | Reached by |
|---|---|---|---|
| `waiting` | Waiting | Soft Steel | the seed |
| `in_progress` | In progress | Clear Blue | `start_claim` |
| `waiting_for_sign_off` | Waiting for sign-off | Dust Rose (it needs a handler) | `record_decision`, an approval over $1,000.00 |
| `decided` | Decided | Mist Teal | `record_decision` otherwise, or `sign_off` |

Decisions (approve, decline, refer) sit side by side in Mist Teal, Slate Blue and Soft Steel.

## The API

Every operation has an `operation_id`, a one-line docstring and no optional inputs. Errors are FastAPI's `{"detail": "..."}`: 404 for an unknown id, 409 for a step the workflow doesn't allow, 422 for invalid input.

| Operation | Route | Used by |
|---|---|---|
| `health` | `GET /api/v1/health` | dashboard |
| `list_claims` | `GET /api/v1/claims` | dashboard, agent CLI |
| `get_claim` | `GET /api/v1/claims/{claim_id}` | agent, dashboard |
| `get_policy` | `GET /api/v1/policies/{policy_id}` | agent, dashboard |
| `get_claim_history` | `GET /api/v1/customers/{customer_id}/claims` | agent, dashboard |
| `get_policy_wording` | `GET /api/v1/policy-wording` | agent |
| `get_agent_instructions` | `GET /api/v1/agent/instructions` | agent, dashboard |
| `list_handlers` | `GET /api/v1/handlers` | dashboard |
| `start_claim` | `POST /api/v1/claims/{claim_id}/start` | agent runner |
| `record_step` | `POST /api/v1/claims/{claim_id}/steps` | agent runner |
| `list_steps` | `GET /api/v1/claims/{claim_id}/steps` | dashboard |
| `record_decision` | `POST /api/v1/claims/{claim_id}/decision` | agent |
| `pay_claim` | `POST /api/v1/claims/{claim_id}/payment` | agent |
| `sign_off` | `POST /api/v1/claims/{claim_id}/sign-off` | dashboard |

`get_claim_history` returns only the earlier claims, not the customer's contact details: the agent needs the history, not the personal data.

## Files

| File | Why it exists |
|---|---|
| `backend/main.py` | the routes and their request and response models |
| `backend/db.py` | the connection, the schema and the status table |
| `backend/seed.py` | `uv run -m backend.seed` resets the database from `data/` |
| `backend/agent_instructions.md` | the agent's instructions, served read only |
| `agent/main.py` | the model, the tools and `run(claim_id, thread_id)` |
| `agent/__main__.py` | `uv run -m agent` works the queue |
| `conftest.py` | a fresh seeded database for every Python test, shared by both suites |
| `dashboard/src/api.ts` | the typed API client and a polling hook |
| `dashboard/src/format.ts` | money, dates and status labels, shared by the pages |
| `dashboard/src/styles.css` | the brand: fonts, colors, light and dark |
| `dashboard/src/App.tsx` | the header, the navigation and the hash routes |
| `dashboard/src/Queue.tsx`, `ClaimPage.tsx`, `Instructions.tsx` | the three pages, each with a `.test.tsx` |
| `e2e/pilot.spec.ts` | replaces `e2e/health.spec.ts` |

The database is `backend/undercover.db` by default, or the path in `UNDERCOVER_DB`; `*.db` is already ignored by git. The backend seeds it on startup when it's missing.

## Phase 1: The records

Build the database and the read side of the API, so everything the agent and the dashboard read is in place.

- The `/api/v1` router. The skeleton's health route moves onto it, along with the dashboard's health check, its tests and the health URL Playwright waits for.
- `backend/db.py`: the schema for `claims`, `policies`, `customers`, `plans`, `add_ons`, `handlers`, `decisions`, `payments` and `steps`.
- `backend/seed.py`: drops and recreates the tables from the five record files named in `data/README.md` (the plans and the add-ons both come from `plans.json`). Claims start as `waiting` (they're `open` in the data). It reads no other folder.
- Routes: `list_claims` (each claim's id, summary, type, customer name, plan, amount claimed, submitted date, status, and the decision's outcome and payout once there is one), `get_claim` (the claim in full with its customer's name, status, decision and payment), `get_policy` (the policy with its plan's limits and the details of its add-ons), `get_claim_history`, `get_policy_wording` and `list_handlers`.
- A test that walks `/openapi.json` and fails if any operation isn't under `/api/v1`, lacks an `operation_id` or a docstring, or has an optional input, so the rules hold for every route added later.

Success criteria:

- [x] `uv run -m backend.seed` prints `Seeded 25 claims, 50 policies, 49 customers, 3 plans, 3 add-ons, 3 handlers`
- [x] `curl -s localhost:8000/api/v1/claims` returns 25 claims, all `"status": "waiting"`, none with a decision
- [x] `curl -s localhost:8000/api/v1/claims/CLM-1001` returns Maya Patel's claim with its story, 3 items, 4 documents, `"decision": null` and `"payment": null`
- [x] `curl -s localhost:8000/api/v1/policies/POL-2001` returns the Premium plan with `"trip_delay_max": 800.0` and `"deductible": 50.0`
- [x] `curl -s localhost:8000/api/v1/customers/CUS-3001/claims` returns one earlier claim, `CLM-0412`, and no email, phone, address or date of birth
- [x] `curl -s localhost:8000/api/v1/policy-wording` returns the wording as `text`, starting `# UnderCover Travel Insurance: Policy Wording`
- [x] `curl -s localhost:8000/api/v1/handlers` returns the three handlers
- [x] `GET /api/v1/claims/CLM-9999` and `GET /api/v1/policies/POL-9999` return 404
- [x] `curl -s localhost:8000/api/v1/health` returns `{"status":"ok"}`, and `GET /api/health` returns 404
- [x] The OpenAPI test passes for every route
- [x] `npm run check:ts` and `npm run e2e` still pass with the health check on `/api/v1`
- [x] Deleting `backend/undercover.db` and starting the backend recreates and seeds it
- [x] `git grep -n evals -- backend agent` prints nothing
- [x] `npm run check:python` passes with coverage of at least 80%

## Phase 2: The claim workflow

Add the operations that change a claim, with the status table and the payment guard.

- `start_claim`: `waiting` to `in_progress`. Starting a claim already in progress returns it as it is.
- `record_step`: takes the thread id, the kind (`tool_call`, `tool_result` or `reply`), the tool's name (empty for a reply) and the content. `list_steps` returns them in order with their times.
- `record_decision`: takes the outcome (`approve`, `decline` or `refer`), the payout, the reasons and the policy section. Only from `in_progress`. The payout must be zero unless the outcome is approve. An approval over the limit leaves the claim `waiting_for_sign_off`; anything else leaves it `decided`.
- `pay_claim`: takes the amount. It's refused (409) unless the claim is approved and the amount equals the approved payout. An amount over the limit is refused until a handler has signed off. Paying a claim that's already paid returns the existing payment.
- `sign_off`: takes the handler id. Only from `waiting_for_sign_off`, and only by a handler with `can_approve_over_limit`. It records the payment of the approved payout with the handler's name, and leaves the claim `decided`. The same handler signing off again gets the same payment back; another handler gets a 409.

Success criteria:

- [x] A test for each allowed transition and each refusal: starting a decided claim, deciding before starting, a second decision that differs from the first, signing off a claim that isn't waiting for sign-off, and signing off as an unknown handler (404)
- [x] A test for each repeat: `start`, the same decision, the same payment and the same sign-off each return 200 with the result of the first call, and the database holds one decision and one payment
- [x] A test that sends the same payment from two threads at once and finds one payment
- [x] The payment guard, by curl on `CLM-1003`:
  - [x] `POST .../start` returns `"status": "in_progress"`
  - [x] `POST .../decision` approving $1,250.00 returns `"status": "waiting_for_sign_off"`
  - [x] `POST .../payment` for 1250 returns 409 with `A payout over $1,000.00 waits for a handler's sign-off`
  - [x] `GET /api/v1/claims/CLM-1003` still shows `"payment": null`
  - [x] `POST .../sign-off` as `HND-01` returns `"status": "decided"` and a payment of 1250 signed off by Dana Whitfield
  - [x] A `POST .../payment` for 1250 now returns 200 with that same payment, and `GET /api/v1/claims/CLM-1003` shows one payment
  - [x] A `POST .../sign-off` as `HND-02` returns 409
- [x] Under the limit, on `CLM-1001`: approving $420.00 leaves it `decided`; paying 400 returns 409 (doesn't match the payout); paying 420 returns 200
- [x] A declined claim refuses payment with 409
- [x] A decision with outcome `maybe`, or a decline with a payout above zero, returns 422
- [x] Two steps posted to `CLM-1001` come back from `list_steps` in order, with their thread id
- [x] `GET /api/v1/claims` shows the decision's outcome and payout for the claims decided above
- [x] `uv run -m backend.seed` puts every claim back to `waiting`
- [x] `npm run check:python` passes with coverage of at least 80%

## Phase 3: The UnderCover Agent

Replace the hello-world agent with one that decides claims through the API.

- `backend/agent_instructions.md`, served by `get_agent_instructions`. The instructions set the goal rather than every step: decide the claim the way a careful handler would, from the claim, the policy, the claim history and the policy wording alone; refer when the claim needs a person's judgment or a document the wording asks for is missing; work out the payout as section 10 of the wording describes; give the reasons in two or three plain sentences and name the section relied on; pay every approved claim, and expect a payout over $1,000 to wait for a handler.
- Tools in `agent/main.py`, one per operation the agent may use: `get_claim`, `get_policy`, `get_claim_history`, `get_policy_wording`, `record_decision` and `pay_claim`. One small helper makes the calls and hands a refusal's `detail` back to the model as text, so a blocked payment is something the agent reads, not a crash. `get_policy` and `get_claim_history` take the claim id and follow it to the policy and the customer, so the agent never guesses an id (in a live run it guessed a customer id from the numbering, was refused, and decided without the history). Every tool hands the model text, so an empty history reads as `[]` rather than nothing.
- `run(claim_id, thread_id)`: starts the claim, fetches the instructions from the API, streams the agent and records each tool call, tool result and reply as a step as it happens, and returns the final reply. The model is `openai/gpt-6-luna` with low reasoning effort, or `MODEL_NAME`, as now.
- `uv run -m agent` works every waiting claim one at a time and prints one line each, such as `CLM-1001 decided: approve $420.00`. `uv run -m agent CLM-1001 CLM-1003` works just those.

Success criteria:

- [x] Stub-model tests (no model is called) for:
  - [x] an approval under the limit: the claim ends `decided` and paid
  - [x] an approval over the limit: the agent's payment is refused, the refusal reaches the model as a tool result, and the claim ends `waiting_for_sign_off` with no payment
  - [x] a decline: the claim ends `decided` with no payment
  - [x] a retry: the stub model pays twice and gets the same payment back both times, not an error
  - [x] the steps: every tool call, tool result and reply is recorded in order with the run's thread id
  - [x] the instructions: the system prompt the model receives is the text from `GET /api/v1/agent/instructions`
  - [x] the command line: it works only waiting claims, or the ones named, and prints a line for each
- [x] `curl -s localhost:8000/api/v1/agent/instructions` returns the instructions
- [x] `git grep -n -E "open\(|data/|backend\." -- agent ':!agent/tests'` prints nothing: the agent reaches nothing except through the API
- [x] Live, with the model (about a cent on the default model, or free with `MODEL_NAME=openrouter/free`): `uv run -m agent CLM-1001` prints its line, and `GET /api/v1/claims/CLM-1001` shows a decision with two or three sentences of reasons and a policy section, and `GET /api/v1/claims/CLM-1001/steps` shows the tool calls that led to it
- [x] `npm run check:python` passes with coverage of at least 80%

## Phase 4: The dashboard, the queue and the instructions

The brand, the app's frame and the two simpler pages.

- `dashboard/index.html` loads Instrument Sans, Instrument Serif and JetBrains Mono from Google Fonts. `styles.css` sets the colors as variables for light and dark mode (by `prefers-color-scheme`), rounded panels with no outline, and JetBrains Mono for ids and amounts.
- `api.ts`: typed functions for each operation the dashboard uses and a `usePolling` hook that refreshes every two seconds.
- `format.ts`: money as `$1,250.00`, dates, and the status and decision labels.
- `App.tsx`: the header with the UnderCover name, links to the queue and the instructions, and the hash routes.
- `Queue.tsx`: a tile for each status with its count, which filters the table when clicked, and a table of claims (id, customer, type, plan, claimed, status, decision, payout), each row linking to its claim.
- `Instructions.tsx`: the agent's instructions, read only, with no way to edit them.

Success criteria:

- [x] Vitest tests for the queue (counts, filtering, rows and links), the instructions page and the routes
- [x] `e2e/health.spec.ts` is replaced by a queue test in `e2e/pilot.spec.ts`
- [x] In the browser with the Playwright MCP server, after `uv run -m backend.seed` and `npm run dev`:
  - [x] `http://localhost:5173` shows the four tiles, with Waiting at 25, and 25 rows
  - [x] `CLM-1002` shows $1,150.00 claimed
  - [x] Clicking the Waiting tile filters the table, and clicking it again shows all claims
  - [x] Clicking a row goes to `#/claims/CLM-1001`
  - [x] `#/instructions` shows the instructions with no text box or edit button
  - [x] The body's computed font is Instrument Sans and the page background is `#F4F6F7`
  - [x] The console has no errors
- [x] `npm run check:ts` passes with coverage of at least 80%

## Phase 5: The claim page

Everything about one claim on one page, updating while the agent works.

- The header: the claim id, the status, the customer, the claim type, the incident date and place, and the amount claimed.
- The claim: the story, the items with their amounts, and each document with its name, type and text.
- The policy: the plan, the add-ons, the trip dates, the travelers, and the customer's earlier claims.
- The decision: the outcome, the payout, the reasons and the policy section, or "No decision yet".
- The payment: paid (with the amount and who signed off, if anyone), not paid, or, when the claim is waiting for sign-off, a choice of handler and a Sign off button.
- The agent's steps: each tool call, tool result and reply in order, with long results folded away until opened.
- The page polls while the claim is open, so the steps and status appear without a reload.

Success criteria:

- [x] Vitest tests for each state of the page: waiting with no decision, in progress with steps, waiting for sign-off with the Sign off form, decided and paid, and a declined claim
- [x] In the browser with the Playwright MCP server, with `CLM-1003` driven by curl to waiting for sign-off as in Phase 2 (approved at $1,250.00, the payment refused):
  - [x] `#/claims/CLM-1003` shows Waiting for sign-off, the payout $1,250.00, the reasons and the section, and the Sign off form
  - [x] Signing off as Dana Whitfield shows Decided and Paid $1,250.00, signed off by Dana Whitfield, without a reload
  - [x] The queue's tiles reflect the change on the next poll
- [x] Live, with the model: with `#/claims/CLM-1002` open, `uv run -m agent CLM-1002` makes the status go to In progress and the steps appear one by one before the decision, checked with screenshots during the run (runs take about 8 seconds, so the page caught each one at 0 steps and at 8 before the decision)
- [x] `npm run check:ts` passes with coverage of at least 80%

## Phase 6: End to end and hand-over

Prove the whole flow in Playwright, run the agent on a few real claims and leave the build ready to use.

- `playwright.config.ts` starts its own backend on port 8001 with its own database (`UNDERCOVER_DB=e2e/undercover-e2e.db`, reseeded on every run) and its own dashboard on port 5174, whose proxy points at port 8001. `dashboard/vite.config.ts` reads the backend's address from `BACKEND_URL`, defaulting to port 8000.
- `e2e/pilot.spec.ts` covers the queue, a claim page, the instructions, and the sign-off flow: the test drives a claim through the API as the agent would (start, a step, an approval of $1,250.00), checks that the payment is refused with 409, then signs off in the browser and sees it paid. No model is called.
- `docs/STATUS.md`: what's built and how to run it.

Success criteria:

- [ ] `npm run e2e` passes with the dev servers stopped, and again with them running
- [ ] A claim decided in the development database is still decided after `npm run check`
- [ ] Live, with the model (a few cents on the default model): after `uv run -m backend.seed`, `uv run -m agent CLM-1001 CLM-1003 CLM-1005 CLM-1012 CLM-1016` prints a line for each. Every claim ends `decided` or `waiting_for_sign_off` with two or three sentences of reasons and a section, and no approval over $1,000.00 has a payment until it's signed off
- [ ] The same five claims look right in the browser with the Playwright MCP server: the queue's counts, each claim's decision and steps, and the Sign off form on each claim over the limit
- [ ] `docs/STATUS.md` lists `npm run dev`, `uv run -m agent`, `uv run -m backend.seed` and `npm run check`, and what each does
- [ ] `npm run check` passes: ruff, pyright, pytest, ESLint, Prettier, tsc, vitest and Playwright

## Not in the pilot

- The claims manual, sign-in, real payments and messages to customers, as the spec says.
- Scoring the agent against `data/evals/`: the evaluations come in a later build.
- Retrying a run that fails partway; such a claim stays in progress until the next `uv run -m backend.seed`. The harness build handles failures.
- Editing the agent's instructions from the dashboard.
- `data/knowledge.json`, `data/policy_wording_short.md` and `data/security/`.
