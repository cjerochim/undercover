import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { Claim, Decision, Step } from "./api";
import { ClaimPage } from "./ClaimPage";
import { stubApi } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const waiting: Claim = {
  claim_id: "CLM-1003",
  status: "waiting",
  decision: null,
  payment: null,
  policy_id: "POL-2003",
  customer_id: "CUS-3003",
  customer_name: "Aiko Tanaka",
  claim_type: "emergency_medical",
  submitted_on: "2026-07-06",
  incident_date: "2026-07-01",
  incident_location: "Kyoto, Japan",
  summary: "Hospital visit abroad after a fall",
  story: "I slipped on wet stairs and broke my wrist.",
  items: [{ description: "Hospital bill", category: "medical", amount: 3800 }],
  amount_claimed: 3800,
  documents: [
    {
      name: "Hospital bill",
      type: "medical_bill",
      content: "Kyoto General Hospital. Total $3,800.00.",
    },
  ],
};

const approval: Decision = {
  outcome: "approve",
  payout: 1250,
  reasons: "The fall is a sudden injury the policy covers.",
  policy_section: "Section 7, Emergency Medical",
  decided_at: "2026-11-28T02:00:00+00:00",
};

const steps: Step[] = [
  {
    step_id: 1,
    thread_id: "t-1",
    kind: "tool_call",
    name: "get_claim",
    content: '{"claim_id": "CLM-1003"}',
    recorded_at: "2026-11-28T02:00:00+00:00",
  },
  {
    step_id: 2,
    thread_id: "t-1",
    kind: "tool_result",
    name: "get_claim",
    content: '{"claim_id": "CLM-1003", "story": "I slipped"}',
    recorded_at: "2026-11-28T02:00:01+00:00",
  },
  {
    step_id: 3,
    thread_id: "t-1",
    kind: "tool_result",
    name: "pay_claim",
    content: "Refused: A payout over $1,000.00 waits for a handler's sign-off",
    recorded_at: "2026-11-28T02:00:02+00:00",
  },
  {
    step_id: 4,
    thread_id: "t-1",
    kind: "reply",
    name: "",
    content: "Approved $1,250.00, waiting for sign-off.",
    recorded_at: "2026-11-28T02:00:03+00:00",
  },
];

function routes(
  claim: Claim,
  claimSteps: Step[] = [],
): Record<string, unknown> {
  return {
    "GET /claims/CLM-1003": claim,
    "GET /claims/CLM-1003/steps": claimSteps,
    "GET /handlers": [
      {
        handler_id: "HND-01",
        name: "Dana Whitfield",
        role: "Senior Claims Handler",
        can_approve_over_limit: true,
      },
    ],
    "GET /policies/POL-2003": {
      policy_id: "POL-2003",
      plan: { name: "UnderCover Premium", deductible: 50 },
      add_ons: [{ add_on: "adventure_sports", name: "Adventure Sports" }],
      purchased_on: "2026-05-01",
      trip: {
        destination: "Kyoto, Japan",
        departs_on: "2026-06-28",
        returns_on: "2026-07-08",
        trip_cost: 4200,
      },
      travelers: ["Aiko Tanaka"],
    },
    "GET /customers/CUS-3003/claims": [
      {
        claim_id: "CLM-0300",
        filed_on: "2025-02-01",
        claim_type: "baggage_delay",
        summary: "Bag arrived a day late",
        outcome: "approved",
        amount_paid: 80,
      },
    ],
  };
}

it("shows a waiting claim in full, with no decision", async () => {
  stubApi(routes(waiting));
  render(<ClaimPage claimId="CLM-1003" />);
  expect(await screen.findAllByText("Waiting")).toHaveLength(2);
  expect(await screen.findByText("UnderCover Premium")).toBeDefined();
  expect(screen.getAllByText("Aiko Tanaka")).toHaveLength(2);
  expect(screen.getByText(waiting.story)).toBeDefined();
  expect(screen.getAllByText("$3,800.00")).toHaveLength(3);
  expect(screen.getByText(/Kyoto General Hospital/)).toBeDefined();
  expect(screen.getByText("Adventure Sports")).toBeDefined();
  expect(screen.getByText(/Bag arrived a day late/)).toBeDefined();
  expect(screen.getByText("No decision yet.")).toBeDefined();
  expect(screen.getByText("Not paid yet.")).toBeDefined();
  expect(screen.getByText("No steps yet.")).toBeDefined();
});

it("shows the agent's steps while it works", async () => {
  stubApi(routes({ ...waiting, status: "in_progress" }, steps));
  render(<ClaimPage claimId="CLM-1003" />);
  expect(await screen.findAllByText("In progress")).toHaveLength(2);
  expect(await screen.findAllByText("Read the claim")).toHaveLength(2);
  expect(screen.getByText(/^2 tool calls/)).toBeDefined();
  expect(screen.getByText('{"claim_id": "CLM-1003"}')).toBeDefined();
  expect(
    screen.getByText('{"claim_id": "CLM-1003", "story": "I slipped"}'),
  ).toBeDefined();
  expect(screen.getAllByText("Refused: Paid the claim")).toHaveLength(2);
  expect(
    screen.getByText(
      "Refused: A payout over $1,000.00 waits for a handler's sign-off",
    ),
  ).toBeDefined();
  expect(
    screen.getByText("Approved $1,250.00, waiting for sign-off."),
  ).toBeDefined();
});

it("opens the full trace at a step, and closes it with Escape", async () => {
  stubApi(routes({ ...waiting, status: "in_progress" }, steps));
  render(<ClaimPage claimId="CLM-1003" />);
  const drawer = await screen.findByRole("dialog", { hidden: true });
  expect(drawer.hasAttribute("inert")).toBe(true);
  fireEvent.click(screen.getAllByRole("button", { name: /Read the claim/ })[0]);
  expect(drawer.hasAttribute("inert")).toBe(false);
  expect(
    within(drawer)
      .getByRole("button", { name: /^Read the claim/ })
      .getAttribute("aria-expanded"),
  ).toBe("true");
  expect(document.activeElement?.getAttribute("aria-label")).toBe(
    "Close the trace",
  );
  const writeText = vi.fn(() => Promise.resolve());
  vi.stubGlobal("navigator", { clipboard: { writeText } });
  fireEvent.click(
    within(drawer).getByRole("button", {
      name: "Copy the response from get_claim",
    }),
  );
  expect(writeText).toHaveBeenCalledWith(
    '{"claim_id": "CLM-1003", "story": "I slipped"}',
  );
  fireEvent.click(
    within(drawer).getByRole("button", { name: "Copy the full trace" }),
  );
  expect(writeText).toHaveBeenLastCalledWith(
    expect.stringContaining('"answer": "Refused: A payout over'),
  );
  fireEvent.keyDown(window, { key: "Escape" });
  expect(drawer.hasAttribute("inert")).toBe(true);
});

it("opens one piece of evidence at a time", async () => {
  stubApi(routes(waiting));
  render(<ClaimPage claimId="CLM-1003" />);
  const story = await screen.findByRole("button", {
    name: /The customer's story/,
  });
  expect(story.getAttribute("aria-expanded")).toBe("true");
  fireEvent.click(screen.getByRole("button", { name: /Line items/ }));
  expect(story.getAttribute("aria-expanded")).toBe("false");
  expect(
    screen
      .getByRole("button", { name: /Line items/ })
      .getAttribute("aria-expanded"),
  ).toBe("true");
});

it("signs off a payout over the limit", async () => {
  const pending = { ...waiting, status: "waiting_for_sign_off" as const };
  const answers = routes({ ...pending, decision: approval }, steps);
  const posted = stubApi(answers);
  render(<ClaimPage claimId="CLM-1003" />);
  expect(await screen.findAllByText("Waiting for sign-off")).toHaveLength(2);
  expect(screen.getByText(approval.reasons)).toBeDefined();
  expect(screen.getByText(/Section 7, Emergency Medical/)).toBeDefined();
  expect(screen.getByText("Paying 33% of the claim")).toBeDefined();
  expect(
    screen.getByText("Over $1,000.00 needs a handler's sign-off"),
  ).toBeDefined();
  const button = screen.getByRole("button", { name: "Sign off $1,250.00" });
  expect(button.hasAttribute("disabled")).toBe(true);

  const decided = {
    ...waiting,
    status: "decided" as const,
    decision: approval,
    payment: {
      amount: 1250,
      signed_off_by: "HND-01",
      paid_at: "2026-11-28T02:05:00+00:00",
    },
  };
  answers["POST /claims/CLM-1003/sign-off"] = decided;
  answers["GET /claims/CLM-1003"] = decided;
  fireEvent.click(screen.getByRole("radio", { name: /Dana Whitfield/ }));
  expect(button.hasAttribute("disabled")).toBe(false);
  fireEvent.click(button);
  expect(
    await screen.findByText(/Paid \$1,250.00, signed off by Dana Whitfield/),
  ).toBeDefined();
  expect(screen.getAllByText("Decided")).toHaveLength(2);
  expect(posted).toEqual([
    { path: "/claims/CLM-1003/sign-off", body: { handler_id: "HND-01" } },
  ]);
});

it("says why a sign-off was refused", async () => {
  const pending = { ...waiting, status: "waiting_for_sign_off" as const };
  stubApi({
    ...routes({ ...pending, decision: approval }),
    "POST /claims/CLM-1003/sign-off": () =>
      new Response(JSON.stringify({ detail: "CLM-1003 is already paid" }), {
        status: 409,
      }),
  });
  render(<ClaimPage claimId="CLM-1003" />);
  fireEvent.click(await screen.findByRole("radio", { name: /Dana Whitfield/ }));
  fireEvent.click(screen.getByRole("button", { name: /Sign off/ }));
  expect(await screen.findByText("CLM-1003 is already paid")).toBeDefined();
});

it("shows a claim paid without a sign-off", async () => {
  stubApi(
    routes({
      ...waiting,
      status: "decided",
      decision: { ...approval, payout: 420 },
      payment: {
        amount: 420,
        signed_off_by: null,
        paid_at: "2026-11-28T02:05:00+00:00",
      },
    }),
  );
  render(<ClaimPage claimId="CLM-1003" />);
  const paid = await screen.findByText(/Paid \$420.00/);
  expect(paid.textContent).not.toContain("signed off");
});

it("shows a declined claim, with no payment", async () => {
  stubApi(
    routes({
      ...waiting,
      status: "decided",
      decision: { ...approval, outcome: "decline", payout: 0 },
    }),
  );
  render(<ClaimPage claimId="CLM-1003" />);
  expect(await screen.findByText("Decline")).toBeDefined();
  expect(screen.getByText("No payment: the claim was declined.")).toBeDefined();
});

function step(
  step_id: number,
  kind: Step["kind"],
  name: string,
  content: string,
): Step {
  return {
    step_id,
    thread_id: "t-2",
    kind,
    name,
    content,
    recorded_at: "2026-11-28T02:00:00+00:00",
  };
}

const reading: Step[] = [
  step(
    1,
    "tool_call",
    "read_section",
    '{"document": "policy_wording", "number": 7}',
  ),
  step(
    2,
    "tool_result",
    "read_section",
    "## 7. Emergency Medical\n\nWe pay...",
  ),
  step(
    3,
    "tool_call",
    "read_section",
    '{"document": "claims_manual", "number": 13}',
  ),
  step(4, "tool_result", "read_section", "Refused: Section 13 not found"),
  step(
    5,
    "tool_call",
    "read_section",
    '{"document": "claims_manual", "number": 9}',
  ),
  step(6, "tool_result", "read_section", "## 9. Repeat claims\n\nBefore..."),
  step(
    7,
    "tool_call",
    "read_section",
    '{"document": "policy_wording", "number": 7}',
  ),
  step(
    8,
    "tool_result",
    "read_section",
    "## 7. Emergency Medical\n\nWe pay...",
  ),
];

it("lists the sections the agent read, once each", async () => {
  stubApi(routes({ ...waiting, status: "in_progress" }, reading));
  render(<ClaimPage claimId="CLM-1003" />);
  const card = await screen.findByRole("region", {
    name: "What the agent read",
  });
  expect(await within(card).findByText("2 sections")).toBeDefined();
  expect(
    within(card)
      .getAllByRole("listitem")
      .map((item) => item.textContent),
  ).toEqual([
    "7. Emergency MedicalPolicy wording",
    "9. Repeat claimsClaims manual",
  ]);
  // Read twice, in the timeline and in the drawer.
  expect(screen.getAllByText("Read Policy wording, section 7")).toHaveLength(4);
});

it("says when the agent has read nothing yet", async () => {
  stubApi(routes(waiting));
  render(<ClaimPage claimId="CLM-1003" />);
  const card = await screen.findByRole("region", {
    name: "What the agent read",
  });
  expect(within(card).getByText("Nothing yet.")).toBeDefined();
});

it("shows a claim that failed and was left for a handler", async () => {
  stubApi(
    routes({ ...waiting, status: "needs_handler" }, [
      step(1, "tool_call", "get_claim", '{"claim_id": "CLM-1003"}'),
      step(2, "tool_result", "get_claim", "{}"),
      step(3, "error", "", "TimeoutError: The model took too long"),
    ]),
  );
  render(<ClaimPage claimId="CLM-1003" />);
  expect(await screen.findAllByText("Needs a handler")).toHaveLength(2);
  expect(await screen.findByText("The claim failed")).toBeDefined();
  expect(screen.getByText(/1 tool call ·/)).toBeDefined();
  fireEvent.click(screen.getByRole("button", { name: /The claim failed/ }));
  expect(
    screen.getByText("TimeoutError: The model took too long"),
  ).toBeDefined();
});
