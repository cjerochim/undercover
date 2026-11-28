import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { Queue } from "./Queue";
import { stubApi, summary } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const claims = [
  summary("CLM-1001", "decided"),
  summary("CLM-1002", "waiting"),
  summary("CLM-1003", "waiting"),
  summary("CLM-1004", "waiting_for_sign_off"),
];

function tile(name: RegExp) {
  return screen.getByRole("button", { name });
}

it("counts the claims in each status", async () => {
  stubApi({ "GET /claims": claims });
  render(<Queue />);
  await screen.findByText("CLM-1001");
  expect(tile(/Waiting$/).textContent).toBe("2Waiting");
  expect(tile(/In progress/).textContent).toBe("0In progress");
  expect(tile(/Waiting for sign-off/).textContent).toBe(
    "1Waiting for sign-off",
  );
  expect(tile(/Decided/).textContent).toBe("1Decided");
});

it("shows a row for each claim, linking to the claim", async () => {
  stubApi({ "GET /claims": claims });
  render(<Queue />);
  const link = await screen.findByRole("link", { name: "CLM-1001" });
  expect(link.getAttribute("href")).toBe("#/claims/CLM-1001");
  expect(screen.getAllByRole("row")).toHaveLength(5);
  expect(screen.getAllByText("$1,150.00")).toHaveLength(4);
  expect(screen.getByText("$420.00")).toBeDefined();
  expect(screen.getByText("Approve")).toBeDefined();
  expect(screen.getAllByText("Trip delay")).toHaveLength(4);
  expect(screen.getAllByText("Jun 24, 2026")).toHaveLength(4);
});

it("filters by status when a tile is clicked, and clears on a second click", async () => {
  stubApi({ "GET /claims": claims });
  render(<Queue />);
  await screen.findByText("CLM-1001");
  fireEvent.click(tile(/Waiting$/));
  expect(tile(/Waiting$/).getAttribute("aria-pressed")).toBe("true");
  expect(screen.getAllByRole("row")).toHaveLength(3);
  expect(screen.queryByText("CLM-1001")).toBeNull();
  fireEvent.click(tile(/Waiting$/));
  expect(screen.getAllByRole("row")).toHaveLength(5);
  fireEvent.click(tile(/In progress/));
  expect(
    screen.getByText("No claims are in progress right now."),
  ).toBeDefined();
});

it("says when it can't reach the backend", async () => {
  stubApi({});
  render(<Queue />);
  expect(await screen.findByText("Can't reach the backend.")).toBeDefined();
});
