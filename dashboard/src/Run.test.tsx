import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { Run } from "./api";
import { RunCard } from "./Run";
import { stubApi } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const running: Run = {
  run_id: 1,
  cap: 5,
  status: "running",
  summary: "",
  todos: [
    { content: "Work CLM-1004 (baggage delay, $186.00)", status: "done" },
    { content: "Work CLM-1013 (trip delay)", status: "in_progress" },
    { content: "Work CLM-1002", status: "left_for_handler" },
    {
      content: "Check for missed claims and write the summary",
      status: "pending",
    },
  ],
  started_at: "2026-12-07T19:48:40+00:00",
  finished_at: null,
};

it("says when there's been no run, with the command to copy", async () => {
  stubApi({ "GET /runs/latest": null });
  const writeText = vi.fn(() => Promise.resolve());
  vi.stubGlobal("navigator", { clipboard: { writeText } });
  render(<RunCard />);
  expect(await screen.findByText("No run yet")).toBeDefined();
  fireEvent.click(
    screen.getByRole("button", { name: "Copy the command to start a run" }),
  );
  expect(writeText).toHaveBeenCalledWith("uv run -m agent --cap 5");
  expect(
    screen.getByRole("button", { name: "Copied the command to start a run" }),
  ).toBeDefined();
});

function bar() {
  return screen.getByRole("button", { name: /Agent run/ });
}

it("starts collapsed, as a bar filled to the run's progress", async () => {
  stubApi({ "GET /runs/latest": running });
  render(<RunCard />);
  await screen.findByRole("button", { name: /Agent run/ });
  expect(bar().getAttribute("aria-expanded")).toBe("false");
  expect(bar().style.getPropertyValue("--share")).toBe("50%");
  expect(bar().textContent).toContain(
    "Agent runRunning · Work CLM-1013 (trip delay)2 of 4 done",
  );
});

it("opens to the whole to-do list with where each item stands", async () => {
  stubApi({ "GET /runs/latest": running });
  render(<RunCard />);
  fireEvent.click(await screen.findByRole("button", { name: /Agent run/ }));
  expect(bar().getAttribute("aria-expanded")).toBe("true");
  expect(screen.getByText(/Running · capped at 5 claims/)).toBeDefined();
  const list = screen.getByRole("list", { name: "To-do list" });
  const items = within(list).getAllByRole("listitem");
  expect(items.map((item) => item.textContent)).toEqual([
    "Work CLM-1004 (baggage delay, $186.00)Done",
    "Work CLM-1013 (trip delay)In progress",
    "Work CLM-1002Left for a handler",
    "Check for missed claims and write the summaryTo do",
  ]);
  expect(
    within(items[0])
      .getByRole("link", { name: "CLM-1004" })
      .getAttribute("href"),
  ).toBe("#/claims/CLM-1004");
});

it("names the next to-do between claims", async () => {
  stubApi({
    "GET /runs/latest": {
      ...running,
      todos: [
        { content: "Work CLM-1004", status: "done" },
        { content: "Work CLM-1013", status: "pending" },
      ],
    },
  });
  render(<RunCard />);
  await screen.findByRole("button", { name: /Agent run/ });
  expect(bar().textContent).toContain("Running · Work CLM-1013");
});

it("says the agent is planning before it writes its list", async () => {
  stubApi({ "GET /runs/latest": { ...running, todos: [] } });
  render(<RunCard />);
  await screen.findByRole("button", { name: /Agent run/ });
  expect(bar().textContent).toContain("Running · planning the run0 of 0 done");
  expect(bar().style.getPropertyValue("--share")).toBe("0%");
  expect(screen.getByText("The agent is planning its run.")).toBeDefined();
});

it("keeps the summary for when the bar is opened", async () => {
  stubApi({
    "GET /runs/latest": {
      ...running,
      cap: 1,
      status: "finished",
      summary: "One claim approved for $186.00.",
      todos: [{ content: "Work CLM-1004", status: "done" }],
    },
  });
  render(<RunCard />);
  await screen.findByRole("button", { name: /Agent run/ });
  expect(bar().textContent).toContain("Agent runFinished1 of 1 done");
  expect(bar().style.getPropertyValue("--share")).toBe("100%");
  expect(screen.getByRole("heading", { name: "Summary" })).toBeDefined();
  expect(screen.getByText("One claim approved for $186.00.")).toBeDefined();
  expect(screen.getByText(/Finished · capped at 1 claim ·/)).toBeDefined();
});

it("says when a run stopped", async () => {
  stubApi({ "GET /runs/latest": { ...running, status: "stopped" } });
  render(<RunCard />);
  await screen.findByRole("button", { name: /Agent run/ });
  expect(bar().textContent).toContain("Agent runStopped");
});
