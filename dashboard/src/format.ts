import type { Outcome, Run, Status, TodoStatus } from "./api";

export const STATUSES: Record<Status, string> = {
  waiting: "Waiting",
  in_progress: "In progress",
  waiting_for_sign_off: "Waiting for sign-off",
  decided: "Decided",
  needs_handler: "Needs a handler",
};

export const TODO_STATUSES: Record<TodoStatus, string> = {
  pending: "To do",
  in_progress: "In progress",
  done: "Done",
  left_for_handler: "Left for a handler",
};

export const RUN_STATUSES: Record<Run["status"], string> = {
  running: "Running",
  finished: "Finished",
  stopped: "Stopped",
};

export const DOCUMENTS: Record<string, string> = {
  policy_wording: "Policy wording",
  claims_manual: "Claims manual",
};

export const OUTCOMES: Record<Outcome, string> = {
  approve: "Approve",
  decline: "Decline",
  refer: "Refer",
};

const dollars = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
});

export function money(amount: number): string {
  return dollars.format(amount);
}

export function label(value: string): string {
  const words = value.replaceAll("_", " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

export function day(iso: string): string {
  return new Date(`${iso}T00:00:00`).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}

export function time(iso: string): string {
  return new Date(iso).toLocaleTimeString("en-US", {
    hour: "numeric",
    minute: "2-digit",
    second: "2-digit",
  });
}

/** The most the agent can pay without a handler's sign-off. */
export const SIGN_OFF_LIMIT = 1000;

export function dollarsAndCents(amount: number): [string, string] {
  const [whole, cents] = money(amount).split(".");
  return [whole, `.${cents}`];
}

/** What a decision pays, in words, such as "Paying 99% of the claim". */
export function paying(
  outcome: Outcome | null,
  payout: number | null,
  claimed: number,
): string {
  if (outcome === "decline") return "Declined, nothing paid";
  if (outcome === "refer") return "Referred to a handler, nothing paid yet";
  if (outcome === null || payout === null) return "No decision yet";
  if (payout >= claimed) return "Paying the claim in full";
  return `Paying ${String(Math.round((payout / claimed) * 100))}% of the claim`;
}

interface SectionCall {
  document: string;
  number: number;
}

/** The document a read_section call asked for, such as "Claims manual". */
export function documentName(call: string): string {
  const asked = (JSON.parse(call) as SectionCall).document;
  return DOCUMENTS[asked] ?? asked;
}

/** The section a read_section call asked for, such as "Claims manual, section 10". */
export function section(call: string): string {
  const { number } = JSON.parse(call) as SectionCall;
  return `${documentName(call)}, section ${String(number)}`;
}
