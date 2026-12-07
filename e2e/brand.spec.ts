import {
  expect,
  test,
  type APIRequestContext,
  type Page,
} from "@playwright/test";

const api = "http://127.0.0.1:8001/api/v1/claims";

// WCAG's minimum contrast for text under 18px.
const READABLE = 4.5;

const SANS = "Geist, system-ui, sans-serif";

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
  for (let attempt = 0; attempt < 2; attempt++) {
    await request.post(`${api}/CLM-1020/start`);
    await request.post(`${api}/CLM-1020/release`);
  }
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
  test(`every pill and pressed control is readable in ${colorScheme} mode`, async ({
    page,
    request,
  }) => {
    await setUp(request);
    // Colors are read straight after a click, so no transition is mid-way.
    await page.emulateMedia({ colorScheme, reducedMotion: "reduce" });
    const failures: string[] = [];

    await page.goto("/");
    await expect(page.locator("html")).toHaveAttribute(
      "data-theme",
      colorScheme,
    );
    for (const status of [
      "in_progress",
      "waiting_for_sign_off",
      "needs_handler",
      "decided",
    ]) {
      await expect(
        page.locator(`.claim-rows .pill.status-${status}`).first(),
      ).toBeVisible();
    }
    failures.push(...(await unreadable(page, ".pill")));
    for (const stage of await page.locator(".stage:enabled").all()) {
      await stage.click();
      failures.push(...(await unreadable(page, '.stage[aria-pressed="true"]')));
      failures.push(
        ...(await unreadable(page, '.segments [aria-pressed="true"]')),
      );
    }

    for (const claimId of ["CLM-1005", "CLM-1012", "CLM-1016"]) {
      await page.goto(`/#/claims/${claimId}`);
      await expect(page.locator(".claim-title .pill")).toBeVisible();
      failures.push(...(await unreadable(page, ".pill")));
    }

    await page.goto("/#/claims/CLM-1004");
    await page.getByText("Dana Whitfield").click();
    failures.push(...(await unreadable(page, ".sign-off .primary")));

    expect(failures).toEqual([]);
  });
}

test("the theme toggle overrides the system setting, and is remembered", async ({
  page,
}) => {
  await page.emulateMedia({ colorScheme: "light" });
  await page.goto("/");
  const html = page.locator("html");
  await expect(html).toHaveAttribute("data-theme", "light");
  await page.getByRole("button", { name: "Switch to dark mode" }).click();
  await expect(html).toHaveAttribute("data-theme", "dark");
  await expect(page.locator("body")).toHaveCSS(
    "background-color",
    "rgb(14, 14, 15)",
  );
  await page.reload();
  await expect(html).toHaveAttribute("data-theme", "dark");
  await expect(
    page.getByRole("button", { name: "Switch to light mode" }),
  ).toBeVisible();
});

test("one font across the product, and mono only for identifiers and the trace", async ({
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
  const outsideMono = () =>
    page
      .locator("body *")
      .evaluateAll((elements) => [
        ...new Set(
          elements
            .filter((element) => !element.closest(".mono, .copy-id"))
            .map((element) => getComputedStyle(element).fontFamily),
        ),
      ]);

  await page.goto("/");
  await expect(page.getByRole("button", { name: /^Expand CLM/ })).toHaveCount(
    25,
  );
  expect(await outsideMono()).toEqual([SANS]);

  await page.goto("/#/instructions");
  await expect(page.getByText(/# Working a claim/)).toBeVisible();
  expect(await outsideMono()).toEqual([SANS]);

  await page.goto("/#/claims/CLM-1005");
  await expect(page.locator(".claim-title .copy-id")).toHaveCSS(
    "font-family",
    /Geist Mono/,
  );
  await page.getByRole("button", { name: "Open full trace" }).click();
  await expect(page.locator(".trace-body pre").first()).toHaveCSS(
    "font-family",
    /Geist Mono/,
  );
  expect(await outsideMono()).toEqual([SANS]);
});
