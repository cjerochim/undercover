import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { App } from "./App";
import { stubApi, summary } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

const routes = {
  "GET /health": { status: "ok" },
  "GET /claims": [summary("CLM-1001", "waiting")],
  "GET /agent/instructions": { text: "The agent's instructions" },
};

it("shows the queue and that the backend is up", async () => {
  stubApi(routes);
  render(<App />);
  expect(await screen.findByText("Backend: up")).toBeDefined();
  expect(
    await screen.findByRole("heading", { name: "Claims queue" }),
  ).toBeDefined();
});

it("shows that the backend is down", async () => {
  stubApi({});
  render(<App />);
  expect(await screen.findByText("Backend: down")).toBeDefined();
});

it("follows the hash to each page", async () => {
  stubApi(routes);
  window.history.replaceState(null, "", "#/instructions");
  render(<App />);
  expect(await screen.findByText("The agent's instructions")).toBeDefined();
  expect(
    screen
      .getByRole("link", { name: "Agent instructions" })
      .getAttribute("aria-current"),
  ).toBe("page");

  act(() => {
    window.history.replaceState(null, "", "#/claims/CLM-1001");
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  });
  expect(
    await screen.findByRole("heading", { name: "CLM-1001" }),
  ).toBeDefined();

  act(() => {
    window.history.replaceState(null, "", "#/");
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  });
  expect(
    await screen.findByRole("heading", { name: "Claims queue" }),
  ).toBeDefined();
});
