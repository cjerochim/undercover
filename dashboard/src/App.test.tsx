import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { App } from "./App";
import { stubApi, stubObserver, summary } from "./testing";

beforeEach(() => {
  stubObserver();
  vi.stubGlobal(
    "matchMedia",
    vi.fn(() => ({
      matches: false,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    })),
  );
});

afterEach(() => {
  cleanup();
  localStorage.clear();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

const routes = {
  "GET /health": { status: "ok" },
  "GET /claims": [summary("CLM-1001", "waiting")],
  "GET /agent/instructions": {
    queue: "The queue instructions",
    claim: "The claim instructions",
  },
};

it("shows the queue and that the backend is up", async () => {
  stubApi(routes);
  render(<App />);
  expect(await screen.findByText("Backend up")).toBeDefined();
  expect(await screen.findByRole("heading", { name: "Claims" })).toBeDefined();
});

it("shows that the backend is down", async () => {
  stubApi({});
  render(<App />);
  expect(await screen.findByText("Backend down")).toBeDefined();
});

it("follows the hash to each page", async () => {
  stubApi(routes);
  window.history.replaceState(null, "", "#/instructions");
  render(<App />);
  expect(await screen.findByText("The claim instructions")).toBeDefined();
  expect(
    screen
      .getByRole("link", { name: "Agent instructions" })
      .getAttribute("aria-current"),
  ).toBe("page");

  act(() => {
    window.history.replaceState(null, "", "#/claims/CLM-1001");
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  });
  expect(await screen.findByText("Loading CLM-1001…")).toBeDefined();

  act(() => {
    window.history.replaceState(null, "", "#/");
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  });
  expect(await screen.findByRole("heading", { name: "Claims" })).toBeDefined();
});

it("follows the system theme until the handler picks one, then remembers it", async () => {
  stubApi(routes);
  render(<App />);
  await screen.findByText("Backend up");
  expect(document.documentElement.dataset.theme).toBe("light");
  fireEvent.click(screen.getByRole("button", { name: "Switch to dark mode" }));
  expect(document.documentElement.dataset.theme).toBe("dark");
  expect(localStorage.getItem("undercover-theme")).toBe("dark");
  cleanup();

  render(<App />);
  expect(
    await screen.findByRole("button", { name: "Switch to light mode" }),
  ).toBeDefined();
});
