import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { Instructions } from "./Instructions";
import { stubApi } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("shows both sets of instructions, read only", async () => {
  stubApi({
    "GET /agent/instructions": {
      queue: "# Running the queue\n\nPlan.",
      claim: "# Working a claim\n\nDecide.",
    },
  });
  render(<Instructions />);
  expect(await screen.findByText(/# Running the queue/)).toBeDefined();
  expect(screen.getByText(/# Working a claim/)).toBeDefined();
  expect(
    screen.getByRole("heading", { name: "Running the queue" }),
  ).toBeDefined();
  expect(
    screen.getByRole("heading", { name: "Working a claim" }),
  ).toBeDefined();
  expect(screen.queryByRole("textbox")).toBeNull();
  expect(screen.queryByRole("button")).toBeNull();
});
