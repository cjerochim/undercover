import { expect, test } from "@playwright/test";

const api = "http://127.0.0.1:8001/api/v1";

test("the queue shows the agent's run as its to-do list changes", async ({
  page,
  request,
}) => {
  const run = (await (
    await request.post(`${api}/runs`, { data: { cap: 2 } })
  ).json()) as { run_id: number };
  const todos = `${api}/runs/${String(run.run_id)}/todos`;
  await request.post(todos, {
    data: {
      todos: [
        { content: "Work CLM-1006", status: "in_progress" },
        { content: "Work CLM-1007", status: "pending" },
      ],
    },
  });

  await page.goto("/");
  const card = page.getByRole("region", { name: "Agent run" });
  await expect(card).toContainText("Running · capped at 2 claims");
  await expect(card).toContainText("0 of 2 done");
  await expect(card.getByRole("list", { name: "Current to-do" })).toContainText(
    "Work CLM-1006In progress",
  );
  await card.getByRole("button", { name: /Agent run/ }).click();
  await expect(
    card.getByRole("list", { name: "To-do list" }).getByRole("listitem"),
  ).toHaveCount(2);

  await request.post(todos, {
    data: {
      todos: [
        { content: "Work CLM-1006", status: "done" },
        { content: "Work CLM-1007", status: "left_for_handler" },
      ],
    },
  });
  await request.post(`${api}/runs/${String(run.run_id)}/finish`, {
    data: { summary: "One claim done and one left for a handler." },
  });
  await expect(card).toContainText("2 of 2 done");
  await expect(card).toContainText("Left for a handler");
  await expect(card).toContainText(
    "One claim done and one left for a handler.",
  );
  await card.getByRole("link", { name: "CLM-1006" }).click();
  await expect(page).toHaveURL(/#\/claims\/CLM-1006$/);
});

test("a claim page shows the sections the agent read", async ({
  page,
  request,
}) => {
  const step = (kind: string, content: string) =>
    request.post(`${api}/claims/CLM-1008/steps`, {
      data: { thread_id: "e2e", kind, name: "read_section", content },
    });
  await step("tool_call", '{"document": "claims_manual", "number": 10}');
  await step("tool_result", "## 10. Meals without receipts\n\nCustomers...");

  await page.goto("/#/claims/CLM-1008");
  const card = page.getByRole("region", { name: "What the agent read" });
  await expect(card).toContainText("1 section");
  await expect(card).toContainText("10. Meals without receiptsClaims manual");
  await expect(
    page.locator(".timeline").getByText("Read Claims manual, section 10"),
  ).toBeVisible();
});

test("a claim that fails twice is left for a handler", async ({
  page,
  request,
}) => {
  for (let attempt = 0; attempt < 2; attempt++) {
    await request.post(`${api}/claims/CLM-1009/start`);
    await request.post(`${api}/claims/CLM-1009/release`);
  }
  await page.goto("/#/claims/CLM-1009");
  await expect(page.locator(".claim-title")).toContainText("Needs a handler");
});

test("the instructions page shows both sets of instructions", async ({
  page,
}) => {
  await page.goto("/#/instructions");
  await expect(
    page.getByRole("heading", { name: "Running the queue" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Working a claim" }),
  ).toBeVisible();
  await expect(page.getByText(/# Running the queue/)).toBeVisible();
  await expect(page.getByText(/# Working a claim/)).toBeVisible();
});
