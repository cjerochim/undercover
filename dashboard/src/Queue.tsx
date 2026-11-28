import { useState } from "react";
import { usePolling, type ClaimSummary, type Status } from "./api";
import { OUTCOMES, STATUSES, day, label, money } from "./format";

const ORDER: Status[] = [
  "waiting",
  "in_progress",
  "waiting_for_sign_off",
  "decided",
];

export function Queue() {
  const { data: claims, failed } = usePolling<ClaimSummary[]>("/claims");
  const [filter, setFilter] = useState<Status | null>(null);

  if (!claims) {
    return (
      <p className="quiet">
        {failed ? "Can't reach the backend." : "Loading the queue…"}
      </p>
    );
  }
  const shown = filter ? claims.filter((c) => c.status === filter) : claims;

  return (
    <>
      <h1>Claims queue</h1>
      <div className="tiles">
        {ORDER.map((status) => (
          <button
            key={status}
            type="button"
            className={`tile status-${status}`}
            aria-pressed={filter === status}
            onClick={() => {
              setFilter(filter === status ? null : status);
            }}
          >
            <span className="count">
              {claims.filter((c) => c.status === status).length}
            </span>
            <span className="tile-label">{STATUSES[status]}</span>
          </button>
        ))}
      </div>
      <section className="panel scroll">
        <table>
          <thead>
            <tr>
              <th>Claim</th>
              <th>Customer</th>
              <th>Type</th>
              <th>Plan</th>
              <th>Submitted</th>
              <th className="number">Claimed</th>
              <th>Status</th>
              <th>Decision</th>
              <th className="number">Payout</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((claim) => (
              <tr key={claim.claim_id}>
                <td>
                  <a className="mono" href={`#/claims/${claim.claim_id}`}>
                    {claim.claim_id}
                  </a>
                  <div className="quiet small">{claim.summary}</div>
                </td>
                <td>{claim.customer_name}</td>
                <td>{label(claim.claim_type)}</td>
                <td>{label(claim.plan)}</td>
                <td className="nowrap">{day(claim.submitted_on)}</td>
                <td className="number mono">{money(claim.amount_claimed)}</td>
                <td>
                  <span className={`badge status-${claim.status}`}>
                    {STATUSES[claim.status]}
                  </span>
                </td>
                <td>{claim.outcome ? OUTCOMES[claim.outcome] : "—"}</td>
                <td className="number mono">
                  {claim.payout === null ? "—" : money(claim.payout)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {filter && shown.length === 0 && (
          <p className="quiet">
            No claims are {STATUSES[filter].toLowerCase()} right now.
          </p>
        )}
      </section>
    </>
  );
}
