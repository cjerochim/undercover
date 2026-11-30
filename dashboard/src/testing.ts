import { vi } from "vitest";
import type { ClaimSummary } from "./api";

/** Stands in for the backend: answers each "METHOD /path" from the routes. */
export function stubApi(routes: Record<string, unknown>) {
  const posted: { path: string; body: unknown }[] = [];
  const fetch = vi.fn((url: string, init?: RequestInit) => {
    const path = url.replace("/api/v1", "");
    const method = init?.method ?? "GET";
    if (method === "POST") {
      posted.push({ path, body: JSON.parse(init?.body as string) as unknown });
    }
    const answer = routes[`${method} ${path}`];
    if (answer === undefined) {
      return Promise.resolve(new Response("{}", { status: 404 }));
    }
    return Promise.resolve(
      typeof answer === "function"
        ? (answer as () => Response)()
        : new Response(JSON.stringify(answer)),
    );
  });
  vi.stubGlobal("fetch", fetch);
  return posted;
}

export function summary(
  claim_id: string,
  status: ClaimSummary["status"],
): ClaimSummary {
  return {
    claim_id,
    summary: `Summary of ${claim_id}`,
    claim_type: "trip_delay",
    customer_name: "Maya Patel",
    plan: "premium",
    amount_claimed: 1150,
    submitted_on: "2026-06-24",
    status,
    outcome: status === "decided" ? "approve" : null,
    payout: status === "decided" ? 420 : null,
  };
}

/** Stands in for IntersectionObserver: call the result to report an entry. */
export function stubObserver(): (entry: object) => void {
  let report: (entry: object) => void = vi.fn();
  vi.stubGlobal(
    "IntersectionObserver",
    class {
      constructor(callback: (entries: object[]) => void) {
        report = (entry) => {
          callback([entry]);
        };
      }
      observe = vi.fn();
      disconnect = vi.fn();
    },
  );
  return (entry) => {
    report(entry);
  };
}
