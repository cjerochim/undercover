import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { act } from "react";
import { Queue } from "./Queue";
import { stubApi, stubObserver, summary } from "./testing";

let observed: (entry: object) => void;

beforeEach(() => {
  observed = stubObserver();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const claims = [
  summary("CLM-1001", "decided"),
  summary("CLM-1002", "waiting"),
  summary("CLM-1003", "waiting"),
  {
    ...summary("CLM-1004", "waiting_for_sign_off"),
    outcome: "approve" as const,
    payout: 1100,
  },
];

function stage(name: RegExp) {
  const stages = screen.getByRole("group", { name: "Filter by stage" });
  return within(stages).getByRole("button", { name });
}

function rows() {
  return screen.getAllByRole("button", { name: /^(Expand|Collapse) CLM/ });
}

it("counts the claims in each stage", async () => {
  stubApi({ "GET /claims": claims });
  render(<Queue />);
  await screen.findByText("Claims");
  expect(stage(/Waiting/).textContent).toBe("2Waiting");
  expect(stage(/In progress/).textContent).toBe("0In progress");
  expect(stage(/In progress/).hasAttribute("disabled")).toBe(true);
  expect(stage(/Sign-off/).textContent).toBe("1Sign-off");
  expect(stage(/Decided/).textContent).toBe("1Decided");
});

it("counts the claims left for a handler as needing someone", async () => {
  stubApi({
    "GET /claims": [...claims, summary("CLM-1005", "needs_handler")],
  });
  render(<Queue />);
  await screen.findByText("Claims");
  expect(stage(/Needs handler/).textContent).toBe("1Needs handler");
  expect(screen.getByText(/claims · 2 need you/)).toBeDefined();
  fireEvent.click(stage(/Needs handler/));
  expect(rows()).toHaveLength(1);
  expect(screen.getAllByText("Needs a handler").length).toBeGreaterThan(0);
});

it("shows the agent's run under the queue", async () => {
  stubApi({
    "GET /claims": claims,
    "GET /runs/latest": {
      run_id: 1,
      cap: 2,
      status: "running",
      summary: "",
      todos: [{ content: "Work CLM-1002", status: "in_progress" }],
      started_at: "2026-12-07T19:48:40+00:00",
      finished_at: null,
    },
  });
  render(<Queue />);
  expect(
    await screen.findByRole("region", { name: "Agent run" }),
  ).toBeDefined();
  expect(
    (await screen.findByRole("button", { name: /Agent run/ })).textContent,
  ).toContain("Running · Work CLM-10020 of 1 done");
});

it("puts the payouts waiting for sign-off first", async () => {
  stubApi({ "GET /claims": claims });
  render(<Queue />);
  expect(
    await screen.findByRole("heading", {
      name: "1 payout is waiting for your sign-off",
    }),
  ).toBeDefined();
  expect(screen.getByText(/\$1,100.00 in total/)).toBeDefined();
  expect(
    screen
      .getByRole("link", { name: /Start with CLM-1004/ })
      .getAttribute("href"),
  ).toBe("#/claims/CLM-1004");
});

it("says when nothing waits for sign-off", async () => {
  stubApi({ "GET /claims": claims.slice(0, 3) });
  render(<Queue />);
  expect(
    await screen.findByRole("heading", {
      name: "Nothing is waiting for your sign-off",
    }),
  ).toBeDefined();
});

it("shows a row for each claim, opening inline to the claim", async () => {
  stubApi({ "GET /claims": claims });
  render(<Queue />);
  await screen.findByText("Claims");
  expect(rows()).toHaveLength(4);
  expect(screen.getAllByText("Trip delay")).toHaveLength(4);
  expect(screen.getAllByText("Approve")).toHaveLength(2);

  const row = screen.getByRole("button", { name: "Expand CLM-1001" });
  expect(row.getAttribute("aria-expanded")).toBe("false");
  fireEvent.click(row);
  expect(row.getAttribute("aria-expanded")).toBe("true");
  expect(row.getAttribute("aria-label")).toBe("Collapse CLM-1001");
  expect(screen.getByText("Paying 37% of the claim")).toBeDefined();
  expect(
    screen.getByRole("link", { name: "Open CLM-1001" }).getAttribute("href"),
  ).toBe("#/claims/CLM-1001");
});

it("filters by stage, and clears on a second click", async () => {
  stubApi({ "GET /claims": claims });
  render(<Queue />);
  await screen.findByText("Claims");
  fireEvent.click(stage(/Waiting/));
  expect(stage(/Waiting/).getAttribute("aria-pressed")).toBe("true");
  expect(rows()).toHaveLength(2);
  fireEvent.click(stage(/Waiting/));
  expect(rows()).toHaveLength(4);

  const segments = screen.getByRole("group", { name: "Filter claims" });
  fireEvent.click(
    within(segments).getByRole("button", { name: /In progress/ }),
  );
  expect(
    screen.getByText("No claims are in progress right now."),
  ).toBeDefined();
});

it("searches by claim, customer or type", async () => {
  stubApi({ "GET /claims": claims });
  render(<Queue />);
  await screen.findByText("Claims");
  fireEvent.click(screen.getByRole("button", { name: "Search claims" }));
  const search = screen.getByRole("searchbox");
  fireEvent.change(search, { target: { value: "clm-1003" } });
  expect(rows()).toHaveLength(1);
  fireEvent.change(search, { target: { value: "nobody" } });
  expect(screen.getByText("No claims match your search.")).toBeDefined();
  fireEvent.click(screen.getByRole("button", { name: "Close search" }));
  expect(rows()).toHaveLength(4);
});

it("says when it can't reach the backend", async () => {
  stubApi({});
  render(<Queue />);
  expect(await screen.findByText("Can't reach the backend.")).toBeDefined();
});

it("copies a claim's id", async () => {
  stubApi({ "GET /claims": claims });
  const writeText = vi.fn(() => Promise.resolve());
  vi.stubGlobal("navigator", { clipboard: { writeText } });
  render(<Queue />);
  fireEvent.click(
    await screen.findByRole("button", { name: "Copy claim ID CLM-1002" }),
  );
  expect(writeText).toHaveBeenCalledWith("CLM-1002");
  expect(
    screen.getByRole("button", { name: "Copied claim ID CLM-1002" }),
  ).toBeDefined();
});

it("lifts the claims header once it sticks to the top", async () => {
  stubApi({ "GET /claims": claims });
  render(<Queue />);
  const heading = await screen.findByRole("heading", { name: "Claims" });
  const header = heading.parentElement;
  expect(header?.classList.contains("stuck")).toBe(false);
  act(() => {
    observed({ isIntersecting: false, boundingClientRect: { top: -10 } });
  });
  expect(header?.classList.contains("stuck")).toBe(true);
  act(() => {
    observed({ isIntersecting: true, boundingClientRect: { top: 40 } });
  });
  expect(header?.classList.contains("stuck")).toBe(false);
});
