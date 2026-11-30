import type { Outcome, Status } from "./api";

export const STATUSES: Record<Status, string> = {
  waiting: "Waiting",
  in_progress: "In progress",
  waiting_for_sign_off: "Waiting for sign-off",
  decided: "Decided",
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
