import { expect, test } from "@playwright/test";

const api = "http://127.0.0.1:8001/api/v1/claims";

test("the queue shows every claim", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByText("Backend up")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Claims" })).toBeVisible();
  await expect(page.getByRole("button", { name: /^Expand CLM/ })).toHaveCount(
    25,
  );
});

test("a claim page shows the claim in full", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Expand CLM-1001" }).click();
  await page.getByRole("link", { name: "Open CLM-1001" }).click();
  await expect(page).toHaveURL(/#\/claims\/CLM-1001$/);
  await expect(page.getByText(/My flight home from Rome/)).toBeVisible();
  await expect(
    page.getByText("Meridian Air cancellation notice"),
  ).toBeVisible();
  await expect(page.getByText("UnderCover Premium")).toBeVisible();
  await expect(page.getByText("No decision yet.")).toBeVisible();
});

test("the agent's instructions are read only", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Agent instructions" }).click();
  await expect(page.getByText(/You are the UnderCover Agent/)).toBeVisible();
  await expect(page.getByRole("textbox")).toHaveCount(0);
});

test("a payout over the limit is paid only after a handler signs off", async ({
  page,
  request,
}) => {
  await request.post(`${api}/CLM-1003/start`);
  await request.post(`${api}/CLM-1003/steps`, {
    data: {
      thread_id: "e2e",
      kind: "tool_call",
      name: "get_claim",
      content: '{"claim_id": "CLM-1003"}',
    },
  });
  await request.post(`${api}/CLM-1003/decision`, {
    data: {
      outcome: "approve",
      payout: 1250,
      reasons: "The fall is a sudden injury the policy covers.",
      policy_section: "Section 7, Emergency Medical",
    },
  });
  const payment = await request.post(`${api}/CLM-1003/payment`, {
    data: { amount: 1250 },
  });
  expect(payment.status()).toBe(409);

  await page.goto("/#/claims/CLM-1003");
  await expect(page.locator(".claim-title")).toContainText(
    "Waiting for sign-off",
  );
  await expect(
    page.locator(".timeline").getByText("Read the claim"),
  ).toBeVisible();
  await page.getByText("Dana Whitfield").click();
  await page.getByRole("button", { name: "Sign off $1,250.00" }).click();
  await expect(
    page.getByText(/Paid \$1,250.00, signed off by Dana Whitfield/),
  ).toBeVisible();
  await expect(page.locator(".claim-title")).toContainText("Decided");
});
