import { useCallback, useEffect, useState } from "react";

export const API = "/api/v1";
const POLL_MS = 2000;

export type Status =
  | "waiting"
  | "in_progress"
  | "waiting_for_sign_off"
  | "decided"
  | "needs_handler";
export type Outcome = "approve" | "decline" | "refer";

export interface ClaimSummary {
  claim_id: string;
  summary: string;
  claim_type: string;
  customer_name: string;
  plan: string;
  amount_claimed: number;
  submitted_on: string;
  status: Status;
  outcome: Outcome | null;
  payout: number | null;
}

export interface Decision {
  outcome: Outcome;
  payout: number;
  reasons: string;
  policy_section: string;
  decided_at: string;
}

export interface Payment {
  amount: number;
  signed_off_by: string | null;
  paid_at: string;
}

export interface Claim {
  claim_id: string;
  status: Status;
  decision: Decision | null;
  payment: Payment | null;
  policy_id: string;
  customer_id: string;
  customer_name: string;
  claim_type: string;
  submitted_on: string;
  incident_date: string;
  incident_location: string;
  summary: string;
  story: string;
  items: { description: string; category: string; amount: number }[];
  amount_claimed: number;
  documents: { name: string; type: string; content: string }[];
}

export interface Policy {
  policy_id: string;
  plan: { name: string; deductible: number };
  add_ons: { add_on: string; name: string }[];
  purchased_on: string;
  trip: {
    destination: string;
    departs_on: string;
    returns_on: string;
    trip_cost: number;
  };
  travelers: string[];
}

export interface PreviousClaim {
  claim_id: string;
  filed_on: string;
  claim_type: string;
  summary: string;
  outcome: string;
  amount_paid: number;
}

export interface Handler {
  handler_id: string;
  name: string;
  role: string;
  can_approve_over_limit: boolean;
}

export interface Step {
  step_id: number;
  thread_id: string;
  kind: "tool_call" | "tool_result" | "reply" | "error";
  name: string;
  content: string;
  recorded_at: string;
}

export interface Instructions {
  queue: string;
  claim: string;
}

export type TodoStatus =
  "pending" | "in_progress" | "done" | "left_for_handler";

export interface Todo {
  content: string;
  status: TodoStatus;
}

export interface Run {
  run_id: number;
  cap: number;
  status: "running" | "finished" | "stopped";
  summary: string;
  todos: Todo[];
  started_at: string;
  finished_at: string | null;
}

export async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(API + path);
  if (!response.ok)
    throw new Error(`${path} answered ${String(response.status)}`);
  return (await response.json()) as T;
}

export async function postJson<T>(path: string, body: unknown): Promise<T> {
  const response = await fetch(API + path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = (await response.json()) as T & { detail?: string };
  if (!response.ok) throw new Error(data.detail);
  return data;
}

export interface Polled<T> {
  data: T | undefined;
  failed: boolean;
  refresh: () => void;
}

export function usePolling<T>(path: string | null): Polled<T> {
  const [data, setData] = useState<T>();
  const [failed, setFailed] = useState(false);
  const [asked, setAsked] = useState(0);
  const refresh = useCallback(() => {
    setAsked((n) => n + 1);
  }, []);

  useEffect(() => {
    if (path === null) return;
    let live = true;
    const load = () => {
      getJson<T>(path).then(
        (value) => {
          if (!live) return;
          setData(value);
          setFailed(false);
        },
        () => {
          if (live) setFailed(true);
        },
      );
    };
    load();
    const timer = setInterval(load, POLL_MS);
    return () => {
      live = false;
      clearInterval(timer);
    };
  }, [path, asked]);

  return { data, failed, refresh };
}
