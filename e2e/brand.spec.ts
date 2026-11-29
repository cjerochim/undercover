import {
  expect,
  test,
  type APIRequestContext,
  type Page,
} from "@playwright/test";

const api = "http://127.0.0.1:8001/api/v1/claims";

// WCAG's minimum contrast for text under 18px.
const READABLE = 4.5;

const SANS = '"Instrument Sans", system-ui, sans-serif';

// Claims no other test touches, set to every status and outcome. Repeating
// these requests is safe, so each test can call this.
async function setUp(request: APIRequestContext) {
  const decide = async (claimId: string, outcome: string, payout: number) => {
    await request.post(`${api}/${claimId}/start`);
    await request.post(`${api}/${claimId}/decision`, {
      data: {
        outcome,
        payout,
        reasons: "The policy covers this.",
        policy_section: "Section 4",
      },
    });
  };
  await request.post(`${api}/CLM-1002/start`);
  await decide("CLM-1004", "approve", 1500);
  await decide("CLM-1005", "approve", 243);
  await request.post(`${api}/CLM-1005/payment`, { data: { amount: 243 } });
  await decide("CLM-1012", "decline", 0);
  await decide("CLM-1016", "refer", 0);
}

function channels(color: string): number[] {
  // Chrome gives color-mix() results as `color(srgb r g b)`, from 0 to 1.
  if (color.startsWith("color(srgb")) {
    return color
      .slice("color(srgb ".length)
      .split(" ")
      .slice(0, 3)
      .map((c) => Number.parseFloat(c) * 255);
  }
  return (color.match(/\d+(\.\d+)?/g) ?? []).slice(0, 3).map(Number);
}

function luminance(color: string): number {
  const [r, g, b] = channels(color)
    .map((c) => c / 255)
    .map((s) => (s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(text: string, background: string): number {
  const a = luminance(text);
  const b = luminance(background);
  return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
}

// Each element's text, with its contrast when it falls short.
async function unreadable(page: Page, selector: string): Promise<string[]> {
  const looks = await page.locator(selector).evaluateAll((elements) =>
    elements.map((element) => {
      const style = getComputedStyle(element);
      return {
        text: element.textContent,
        color: style.color,
        background: style.backgroundColor,
      };
    }),
  );
  expect(looks.length).toBeGreaterThan(0);
  return looks
    .map((look) => ({ ...look, ratio: contrast(look.color, look.background) }))
    .filter((look) => look.ratio < READABLE)
    .map((look) => `${look.text}: ${look.ratio.toFixed(2)}`);
}

for (const colorScheme of ["light", "dark"] as const) {
  test(`every chip is readable in ${colorScheme} mode`, async ({
    page,
    request,
  }) => {
    await setUp(request);
    await page.emulateMedia({ colorScheme });
    const failures: string[] = [];

    await page.goto("/");
    for (const status of ["in_progress", "waiting_for_sign_off", "decided"]) {
      await expect(
        page.locator(`.badge.status-${status}`).first(),
      ).toBeVisible();
    }
    failures.push(...(await unreadable(page, ".badge")));
    for (const tile of await page.locator(".tile").all()) {
      await tile.click();
      failures.push(...(await unreadable(page, '.tile[aria-pressed="true"]')));
    }

    for (const claimId of ["CLM-1005", "CLM-1012", "CLM-1016"]) {
      await page.goto(`/#/claims/${claimId}`);
      await expect(page.locator(".decision .badge")).toBeVisible();
      failures.push(...(await unreadable(page, ".badge")));
    }

    await page.goto("/#/claims/CLM-1004");
    await page.getByRole("combobox").selectOption({ label: "Dana Whitfield" });
    failures.push(...(await unreadable(page, ".sign-off button")));

    expect(failures).toEqual([]);
  });
}

test("one font across the product, and mono only for the agent's steps", async ({
  page,
  request,
}) => {
  await setUp(request);
  await request.post(`${api}/CLM-1005/steps`, {
    data: {
      thread_id: "e2e-brand",
      kind: "tool_call",
      name: "get_claim",
      content: '{"claim_id": "CLM-1005"}',
    },
  });
  const outsideSteps = () =>
    page
      .locator("body *")
      .evaluateAll((elements) => [
        ...new Set(
          elements
            .filter((element) => !element.closest(".steps"))
            .map((element) => getComputedStyle(element).fontFamily),
        ),
      ]);

  await page.goto("/");
  await expect(page.getByRole("row")).toHaveCount(26);
  expect(await outsideSteps()).toEqual([SANS]);

  await page.goto("/#/instructions");
  await expect(page.getByText(/You are the UnderCover Agent/)).toBeVisible();
  expect(await outsideSteps()).toEqual([SANS]);

  await page.goto("/#/claims/CLM-1005");
  await expect(page.locator(".steps code").first()).toHaveCSS(
    "font-family",
    /JetBrains Mono/,
  );
  await expect(page.locator(".decision .badge")).toBeVisible();
  expect(await outsideSteps()).toEqual([SANS]);
});
