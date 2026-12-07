# Plan: the agent's harness

The harness from `docs/HARNESS.md`. The UnderCover Agent becomes two agents. A queue agent runs the whole queue: it plans its run as a to-do list, hands each claim to a claim agent and finishes with a summary. A claim agent works one claim from a clean start, looks up only the sections of the policy wording and the claims manual it needs, and reports back in one line. Failures are put right by the harness, not by a person: a claim that fails goes back in the queue, and a claim that fails twice is left for a handler.

Five phases, each building on the last: the backend, the claim agent, the queue agent, the dashboard, then a live run and the hand-over.

## Design choices

- **Our own harness on `create_agent`, not Deep Agents.** The brief says no new agent framework. The labs showed what a harness needs: a to-do list, subagents, retries and a check before stopping. Each is a few lines here. The to-do list and the subagent are plain tools, and the retries and call limits use LangChain's own middleware, which is part of the stack we already use.
- **Two agents, one per job.** The queue agent's tools work the queue: `list_waiting_claims`, `write_todos`, `work_claim` and `finish_run`. The claim agent keeps the pilot's tools for one claim, plus the section look-ups. `work_claim` runs the claim agent on a fresh thread and returns one line, such as `CLM-1001 decided: approve $420.00`. The queue agent's context grows by about one line per claim, so each step costs about the same at the end of a run as at the start.
- **The to-do list lives in the backend.** LangChain's `TodoListMiddleware` keeps the list inside the agent's memory, where the dashboard can't see it. Our `write_todos` tool sends the whole list to the backend each time, the way that middleware's tool does, so the backend stores it and the queue page shows it. Each item has text and a status: `pending`, `in_progress`, `done` or `left_for_handler`. The agent owns the list. The harness doesn't edit it.
- **The harness enforces the rules the brief puts on a run.** The prompt doesn't. The run object in `agent/queue_agent.py` holds the cap and the claims it has taken. `work_claim` refuses a new claim once the cap is reached, and a retry of a claim the run already took doesn't count again. `finish_run` checks for missed claims: while the run is under its cap and a claim within its scope is still waiting, it refuses and names the claims, so the agent goes back and works them. If the model stops without calling `finish_run`, the runner finishes the run with the model's last reply as the summary, so a run is never left open.
- **Failure is handled in one place, `work_claim`.** If the claim agent raises an error (a timeout, a provider error that survived the retries, too many model calls), or ends without recording a decision, `work_claim` records an `error` step on the claim and calls the backend's new `release_claim`. The backend counts the claim's failures. After the first failure the claim goes back to `waiting`, and the queue agent picks it up again (the missed-claim check also makes sure of that). After the second it moves to a new status, `needs_handler`. The run carries on either way. A claim that failed after it was decided is left as it is, because the backend only releases claims that are in progress.
- **No claim is decided or paid twice.** This needs no new code. The pilot's backend already makes decisions and payments idempotent by claim id, and `start_claim` refuses decided claims. A retry starts from `waiting`, with no decision on file.
- **A new status for "left for a handler".** Recording a `refer` decision for a failure would mix up the agent's judgment with a crash, and would skew the evaluations later on. `needs_handler`, labeled "Needs a handler", says what happened. It uses the brand's blue, which is for what waits on a handler. What a handler does with such a claim isn't part of this brief.
- **Stuck claims from a killed run are cleared at the next start.** `start_run` marks any earlier run that never finished as `stopped` and, only when it stopped one, puts the in-progress claims back to `waiting`. This covers a Ctrl-C, which `work_claim` can't catch. Only one run happens at a time, so this is safe.
- **Documents by section.** The backend splits the policy wording and the manual on their `##` headings (12 and 14 numbered sections). The claim agent gets `list_sections(document)`, which returns the section titles, and `read_section(document, number)`, which returns one section. `get_policy_wording` and its route go. Each `read_section` call is a step on the claim, so the claim page's "What the agent read" list comes from the steps and needs no new storage.
- **Retries and limits through middleware.** Both agents get `ModelRetryMiddleware` for timeouts and provider errors, and the model gets a 120-second timeout. The claim agent gets `ModelCallLimitMiddleware(run_limit=30, exit_behavior="error")`, so a model that loops fails the claim (and the claim is retried) instead of running up a bill.
- **The model.** `deepseek/deepseek-v4.1-flash` with low reasoning effort by default. `MODEL_NAME` still overrides it, for both agents.
- **Two sets of instructions, both served by the API.** `backend/instructions/queue.md` (running the queue) and `backend/instructions/claim.md` (working a claim, rewritten from the policy wording and the manual). `get_agent_instructions` returns both, and the instructions page shows both. I don't open `data/evals/`.
- **The command line.** `uv run -m agent` works every waiting claim, `uv run -m agent --cap 5` works five, and `uv run -m agent CLM-1001` works the named claims, through the queue agent with the run's scope set to those claims and its cap to their number. Each `work_claim` line is printed as it happens, and the summary at the end.

## Statuses

| Status | Label | Reached by |
|---|---|---|
| `waiting` | Waiting | the seed, `release_claim` after a first failure, `start_run` for a stuck claim |
| `in_progress` | In progress | `start_claim` |
| `waiting_for_sign_off` | Waiting for sign-off | `record_decision`, an approval over $1,000.00 |
| `decided` | Decided | `record_decision` otherwise, or `sign_off` |
| `needs_handler` | Needs a handler | `release_claim` after a second failure |

## The API

New and changed operations. Each has an `operation_id`, a one-line docstring and no optional inputs, as before.

| Operation | Route | Used by |
|---|---|---|
| `list_sections` | `GET /api/v1/documents/{document}` | claim agent |
| `read_section` | `GET /api/v1/documents/{document}/sections/{number}` | claim agent |
| `get_agent_instructions` | `GET /api/v1/agent/instructions`, now `{queue, claim}` | both agents, dashboard |
| `release_claim` | `POST /api/v1/claims/{claim_id}/release` | queue agent |
| `start_run` | `POST /api/v1/runs`, body `{cap}` | queue agent |
| `get_latest_run` | `GET /api/v1/runs/latest`, the run or `null` | dashboard |
| `record_todos` | `POST /api/v1/runs/{run_id}/todos`, body `{todos: [{content, status}]}`, replaces the list | queue agent |
| `finish_run` | `POST /api/v1/runs/{run_id}/finish`, body `{summary}` | queue agent |

`document` is `policy_wording` or `claims_manual`. `get_policy_wording` is removed. A run is `{run_id, cap, status (running, finished or stopped), summary, todos, started_at, finished_at}`. `record_step` accepts a fourth kind, `error`.

## Files

| File | Why |
|---|---|
| `backend/db.py` | `claims.failures`, the `runs` table (its to-do list as a JSON column), the `release` and `hand over` moves |
| `backend/main.py` | the new routes |
| `backend/instructions/queue.md`, `claim.md` | the two sets of instructions; `claim.md` replaces `backend/agent_instructions.md` |
| `agent/main.py` | the shared API helpers, the model and the claim agent, with the section tools and middleware |
| `agent/queue_agent.py` (new) | the run, the queue agent's four tools and `run_queue`. It's new because it's a second agent with its own tools, and adding it to `main.py` would mix the two jobs |
| `agent/__main__.py` | the command line with `--cap` |
| `agent/tests/test_queue_agent.py` (new) | the queue agent's tests |
| `dashboard/src/Run.tsx` (new), `Run.test.tsx` | the queue page's run card with the to-do list. It's new because `Queue.tsx` is already 460 lines |
| `dashboard/src/api.ts`, `format.ts`, `Queue.tsx`, `ClaimPage.tsx`, `Trace.tsx`, `Instructions.tsx`, `styles.css` | the new status, the run, the sections read, error steps, two sets of instructions |
| `e2e/harness.spec.ts` (new) | the run card and the sections read, driven through the API |

## Phase 1: The backend

Everything the two agents and the dashboard will need: documents by section, runs with their to-do lists, and releasing a claim that failed.

- Section splitting: a document's sections come from its `##` headings. `list_sections` returns `[{number, title}]`, and `read_section` returns the section's text with its heading. An unknown section gets a 404, and an unknown document a 422.
- `release_claim`: from `in_progress` only. It adds one to the claim's failures and moves the claim to `waiting`, or to `needs_handler` at the second failure (`MAX_ATTEMPTS = 2`). `list_claims` and `get_claim` show `needs_handler` like any status.
- Runs: `start_run` creates a run with its cap. It first stops any unfinished run and returns in-progress claims to `waiting`. `record_todos` replaces the run's list. `finish_run` stores the summary and the time, and refuses (409) a run that has already finished. `get_latest_run` returns the newest run with its to-do list, or `null` before the first run.
- Instructions: `backend/agent_instructions.md` moves to `backend/instructions/claim.md`, with a first `queue.md`. Both are finished in Phases 2 and 3. `get_agent_instructions` returns `{"queue": ..., "claim": ...}`.
- `record_step` takes the kind `error`.

Success criteria:

- [x] `curl -s localhost:8000/api/v1/documents/claims_manual` lists 14 sections, the 9th titled `Repeat claims`
- [x] `curl -s localhost:8000/api/v1/documents/claims_manual/sections/10` returns the text of `## 10. Meals without receipts` and nothing from section 11
- [x] `curl -s localhost:8000/api/v1/documents/policy_wording` lists 12 sections; `.../sections/13` returns 404 and `/documents/handbook` returns 422 (not one of the two documents)
- [x] `GET /api/v1/policy-wording` returns 404
- [x] Tests: releasing an in-progress claim puts it back to `waiting`; starting and releasing it again leaves it `needs_handler`; releasing a waiting or decided claim returns 409; a released claim can be started again
- [x] Tests: `start_run` with cap 5 returns a running run with no to-dos; `record_todos` twice keeps only the second list; a to-do with status `maybe` returns 422; `finish_run` stores the summary and a second `finish_run` returns 409; `get_latest_run` returns `null` on a fresh database and the newest run otherwise
- [x] Test: with a claim in progress and a run unfinished, `start_run` marks the old run `stopped` and puts the claim back to `waiting`, with no failure counted
- [x] `curl -s localhost:8000/api/v1/agent/instructions` returns `queue` and `claim`
- [x] The OpenAPI test passes for every route, new ones included
- [x] `uv run -m backend.seed` resets failures and removes every run
- [x] `npm run check:python` passes with coverage of at least 80%

## Phase 2: The claim agent

The pilot's agent becomes the claim agent. It looks up the documents by section, follows the manual, runs on DeepSeek V4.1 Flash, and fails cleanly.

- Tools: `get_claim`, `get_policy`, `get_claim_history`, `list_sections`, `read_section`, `record_decision` and `pay_claim`. `get_policy_wording` goes.
- `backend/instructions/claim.md`, rewritten from the policy wording and the manual: work the claim in the order of section 4 of the manual. Start from the contents of both documents, read the sections the claim needs (the benefit's section of the wording, its exclusions, section 10 on the payout, and the parts of the manual that apply), and nothing else. The wording comes first, and the manual covers what it leaves open. Refer only for the reasons in section 2 of the manual. Check the claim history for a third claim in 12 months. Name the sections relied on, and pay every approval, expecting a payout over $1,000 to wait for sign-off.
- `model()`: `deepseek/deepseek-v4.1-flash`, low reasoning effort, a 120-second timeout, or `MODEL_NAME`.
- `run(claim_id, thread_id, llm)` adds `ModelRetryMiddleware` and `ModelCallLimitMiddleware` and reads `claim` from the instructions. Otherwise it's unchanged.
- `work_claim_once(claim_id, llm)` in `agent/main.py`: runs the claim on a fresh thread id. If `run` raises, or the claim is still in progress afterwards, it records an `error` step with what went wrong and calls `release_claim`. It returns one line: `CLM-1001 decided: approve $420.00`, `CLM-1004 failed (model call limit reached), back in the queue` or `CLM-1004 failed again (...), left for a handler`.

Success criteria:

- [x] The pilot's stub-model tests pass, updated for the section tools: approval under the limit, over the limit, decline, a repeated payment, the steps in order and the command-line tests
- [x] Test: the system prompt is the `claim` text from `GET /api/v1/agent/instructions`
- [x] Test: `read_section` through the tool returns the manual's section 10, and its call and result are recorded as steps on the claim
- [x] Test: a stub model that raises partway leaves the claim `waiting` with one failure, the steps up to the error plus an `error` step recorded, and the line says it's back in the queue
- [x] Test: a stub model that stops without a decision is treated the same way
- [x] Test: a second failure on the same claim leaves it `needs_handler`
- [x] Test: a claim that raises after its decision is recorded stays decided and isn't released
- [x] Test: `model()` defaults to `deepseek/deepseek-v4.1-flash` and `MODEL_NAME` overrides it
- [x] `git grep -n -E "open\(|data/|backend\." -- agent ':!agent/tests'` prints nothing, and `git grep -n evals -- backend agent` prints nothing
- [x] Live, with the model (well under a cent): after `uv run -m backend.seed`, a script runs `work_claim_once("CLM-1001")`. It prints a decided line, and the claim's steps show `list_sections` and `read_section` calls, with no whole document read
- [x] `npm run check:python` passes with coverage of at least 80%

## Phase 3: The queue agent

One run works the queue: it plans, delegates each claim, recovers from failures and checks before it finishes.

- `agent/queue_agent.py`:
  - The run: its id, cap, scope (the named claims, or the whole queue) and the claims it has taken.
  - `list_waiting_claims()`: the waiting claims within the scope, each with id, type, summary, amount claimed and submitted date, and the cap with how many claims the run has taken so far.
  - `write_todos(todos)`: sends the whole list to `record_todos` and returns it.
  - `work_claim(claim_id)`: refuses a claim outside the scope, or a new claim once the cap is reached. Otherwise it runs `work_claim_once` and returns its line.
  - `finish_run(summary)`: refuses while the run is under its cap and a claim in scope is still waiting, naming those claims. Otherwise it calls `finish_run` on the backend.
  - `run_queue(cap, claim_ids, llm, claim_llm)`: starts the run, then streams the queue agent with `ModelRetryMiddleware` and a recursion limit sized to the cap. It finishes the run if the agent didn't, and returns the summary. `claim_llm` is a function from claim id to model, so tests can give each claim its own stub.
- `backend/instructions/queue.md`: list the waiting claims, choose the order (for example, the simplest first, so most claims finish early), write a to-do for each claim within the cap, and keep the list up to date: one item in progress at a time, done or left for a handler as each line comes back. Put a failed claim back on the list and try it again. Finish with a short summary for the handlers: how many were approved, declined and referred, the payouts waiting for sign-off, and any claims left for a handler.
- `agent/__main__.py`: `uv run -m agent [--cap N] [CLM-...]`. With no cap it covers every waiting claim.

Success criteria, each a stub-model test on the real backend (no model is called):

- [x] The to-do list is stored: after the run, `GET /api/v1/runs/latest` holds the list the stub last wrote, and the run is `finished` with the stub's summary
- [x] The cap: a run capped at 2 whose stub asks for 3 claims works 2. The third `work_claim` is refused with the cap in the message, and 23 claims stay `waiting`
- [x] A failed claim doesn't stop the run: with the claim stub for `CLM-1002` raising, the run still decides `CLM-1001` and `CLM-1003` and finishes
- [x] A failed claim is retried: `CLM-1002` fails on its first attempt and is decided on its second, ending `decided` with steps from two thread ids and one `error` step
- [x] A claim that fails twice ends `needs_handler`, and the run finishes
- [x] The check for missed claims: a stub that calls `finish_run` after one claim of a cap of 2 is refused with the waiting claims named, works a second claim, and then finishes. A run whose scope has no waiting claims left finishes under its cap
- [x] A stub that stops without calling `finish_run` still leaves the run `finished`
- [x] The system prompt is the `queue` text from the API
- [x] The command line: `--cap 5` passes the cap, named claims set the scope, and each line and the summary are printed
- [x] Live, with the model (a few cents): after `uv run -m backend.seed`, `uv run -m agent --cap 2` prints two lines and a summary. `GET /api/v1/runs/latest` shows a finished run whose to-dos are all done or left for a handler, and 23 claims are still `waiting`
- [x] `npm run check:python` passes with coverage of at least 80%

## Phase 4: The dashboard

The team can watch the run, see what the agent read and read both sets of instructions.

- `Run.tsx`: a card on the queue page for the latest run. It shows its status (Running, Finished or Stopped), the cap, a count such as "3 of 6 done", and the to-do list, each item with its text and a status pill (To do, In progress, Done, Left for a handler, the last in the handler blue). Claim ids in an item link to the claim. The summary shows once the run finishes. With no run yet, the card says so. It polls every two seconds like the rest of the page.
- `needs_handler` across the dashboard: its label, a pill in the handler blue, a square and a filter on the queue card, and the claim page's status.
- The claim page: a "What the agent read" panel listing each section it read, such as "Claims manual, 10. Meals without receipts", taken from the `read_section` steps, and "Nothing yet" before the first one. The trace names the new tools ("Read a section", "Listed the sections") and shows an `error` step as a failure.
- `Instructions.tsx`: two parts, "Running the queue" and "Working a claim", read only.
- `e2e/harness.spec.ts`: drives a run through the API (start, two to-do lists, finish) and checks the queue page's card. It records a `read_section` call and result on a claim and checks the claim page's panel. It also checks the instructions page shows both parts. No model is called.

Success criteria:

- [x] Vitest: the run card with no run, running with to-dos in each status, and finished with its summary; the `needs_handler` pill and filter; the claim page's panel with and without sections read; an error step in the trace; the instructions page's two parts
- [x] `npm run e2e` passes, including `e2e/harness.spec.ts`
- [x] In the browser (Playwright driven by a script, as no Playwright MCP server was connected), after `uv run -m backend.seed`, `npm run dev` and a run driven by curl: the card shows the to-do list, and the list changes on the next poll after another `record_todos`, with no reload
- [x] A claim released twice by curl shows "Needs a handler" in blue on the queue and on its page
- [x] Light and dark mode both match `docs/BRAND.md`, and the console has no errors
- [x] `npm run check:ts` passes with coverage of at least 80%

## Phase 5: A live run and the hand-over

Prove the harness on the real model as the brief asks, and bring the documents up to date.

- `docs/SPEC.md`: the claims manual comes off "Not for now". The agent reads the sections of the wording and the manual it needs, the claim page shows what it read, there's a new status for claims left for a handler, and the team sees the run's to-do list.
- `docs/TECH_STACK.md`: the two agents and their entry points (`run_queue` and `run`), the middleware, and DeepSeek V4.1 Flash as the default.
- `docs/STATUS.md`: what's built, the new command line, and the known limits (the run is started from the command line, and what a handler does with a claim left for them comes later).

Success criteria:

- [x] Live, with the default model (a few cents): after `uv run -m backend.seed`, `uv run -m agent --cap 5` works five claims on its own and prints five lines and a summary
- [x] During that run, screenshots taken by a Playwright script (no Playwright MCP server was connected) show the run card's to-do list being written, then items moving to in progress and done. Afterwards, each of the five claims shows its steps and its "What the agent read" panel, with sections of the wording and, where it applies, the manual
- [x] After the run, 20 claims are still `waiting`, none is `in_progress`, and no approval over $1,000.00 has a payment
- [x] `docs/SPEC.md`, `docs/TECH_STACK.md` and `docs/STATUS.md` describe the product as it now is
- [x] `npm run check` passes: ruff, pyright, pytest, ESLint, Prettier, tsc, vitest and Playwright

## Not in this build

- A button to start a run from the dashboard. Runs start from the command line, as in the pilot.
- What a handler does with a claim left for them.
- Scoring the agent against `data/evals/`, which comes in a later build.
- Durable state across a crash of the queue agent itself, beyond clearing stuck claims at the next start.
