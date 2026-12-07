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

it("says when there's been no run", async () => {
  stubApi({ "GET /runs/latest": null });
  render(<RunCard />);
  expect(await screen.findByText(/No run yet/)).toBeDefined();
});

it("starts collapsed, showing the progress and the to-do in progress", async () => {
  stubApi({ "GET /runs/latest": running });
  render(<RunCard />);
  const toggle = await screen.findByRole("button", { name: /Agent run/ });
  expect(toggle.getAttribute("aria-expanded")).toBe("false");
  expect(screen.getByText(/Running · capped at 5 claims/)).toBeDefined();
  expect(screen.getByText("2 of 4 done")).toBeDefined();
  const current = screen.getByRole("list", { name: "Current to-do" });
  expect(current.textContent).toBe("Work CLM-1013 (trip delay)In progress");
});

it("opens to the whole to-do list with where each item stands", async () => {
  stubApi({ "GET /runs/latest": running });
  render(<RunCard />);
  fireEvent.click(await screen.findByRole("button", { name: /Agent run/ }));
  expect(
    screen
      .getByRole("button", { name: /Agent run/ })
      .getAttribute("aria-expanded"),
  ).toBe("true");
  expect(screen.queryByRole("list", { name: "Current to-do" })).toBeNull();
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

it("shows the next to-do between claims", async () => {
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
  const current = await screen.findByRole("list", { name: "Current to-do" });
  expect(current.textContent).toBe("Work CLM-1013To do");
});

it("says the agent is planning before it writes its list", async () => {
  stubApi({ "GET /runs/latest": { ...running, todos: [] } });
  render(<RunCard />);
  expect(
    await screen.findByText("The agent is planning its run."),
  ).toBeDefined();
  expect(
    screen.getByRole("button", { name: /Agent run/ }).hasAttribute("disabled"),
  ).toBe(true);
});

it("shows the summary once the run finishes", async () => {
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
  expect(
    await screen.findByText("One claim approved for $186.00."),
  ).toBeDefined();
  expect(screen.getByText(/Finished · capped at 1 claim ·/)).toBeDefined();
  expect(screen.queryByRole("list", { name: "Current to-do" })).toBeNull();
});

it("says when a run stopped before it finished", async () => {
  stubApi({ "GET /runs/latest": { ...running, status: "stopped" } });
  render(<RunCard />);
  expect(
    await screen.findByText("The run stopped before it finished."),
  ).toBeDefined();
});
