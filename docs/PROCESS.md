# Process

`uv sync` and `npm install` at the repo root install everything, including a git pre-commit hook. `npm run dev` starts the backend and the dashboard.

`npm run check` runs every check:

- Python: ruff (lint and format), pyright in strict mode, and pytest with 95% coverage, branches included
- TypeScript: ESLint, Prettier, tsc, and vitest with 95% of statements and 85% of branches covered
- Playwright end-to-end tests

The pre-commit hook runs the format, lint, type and unit test checks on every commit.

## Planning

When asked to plan, as in "Please plan the pilot", write the plan to `docs/PLAN.md` and write no code.

- Split the work into phases, usually 5 or 6, each building on the last.
- Give each phase detailed success criteria that you can verify yourself: tests that pass, commands and their output, API calls and their responses, and pages you check in the browser with the Playwright MCP server. Write each one as a checkbox.
- Then stop and wait until you are asked to implement the plan.

## Implementing

When asked to implement the plan, as in "Please implement the plan for the pilot", build every phase in order without stopping. For each phase:

1. Build it, with tests.
2. Check every success criterion and fix whatever fails.
3. Tick off its criteria in `docs/PLAN.md` and update `docs/STATUS.md`.
4. Commit. The pre-commit hook runs the checks; if it fails, fix the problem and commit again.

When the last phase is done, run `npm run check` and report the results.

## Bugs, refactors and reviews

- Fix a bug test-first: write a test that fails because of the bug, then fix it.
- A refactor changes no behavior and goes in its own commits, never with a behavior change.
- An API change is deliberate: delete `backend/tests/openapi.json`, rerun the tests and commit the new snapshot with the change. A refactor never changes it.
- A human review goes in `docs/HUMAN_REVIEW_<NAME>.md` and is applied as a refactor. When a review sets a new rule, add it to `docs/CODE_STANDARDS.md`.

## Rules

- Add tests with each change. Tests never call a model; use a stub model.
- Outside a plan, commit each change once you have checked it.
- Run `npm run check` before you hand work over.
- Before you hand work over, have the diff reviewed against `docs/CODE_STANDARDS.md` by a reviewer who doesn't see your reasoning (a subagent given only the code and the standards, or `/code-review`), and fix what holds up. File sizes and the order of a feature's file are checked here, not by a tool.
- Stage only the files of the change, never `git add -A` or `git add .`, so no unrelated work is swept in.
- Never use `git commit --no-verify`.
- Never lower a threshold, turn off a rule or exclude a file to get a green run. If a rule looks wrong, stop and ask.
- Keep `docs/STATUS.md` up to date.
- Never push.
- Don't open `data/evals/` unless you're asked to.
- Everything must work on Windows: write `package.json` scripts as `uv run` commands or `.mjs` files.
