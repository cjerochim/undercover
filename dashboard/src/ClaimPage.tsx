import { useState, type SyntheticEvent } from "react";
import {
  postJson,
  usePolling,
  type Claim,
  type Handler,
  type Policy,
  type PreviousClaim,
  type Step,
} from "./api";
import { OUTCOMES, STATUSES, day, label, money, time } from "./format";

const TOOLS: Record<string, string> = {
  get_claim: "Read the claim",
  get_policy: "Read the policy",
  get_claim_history: "Read the claim history",
  get_policy_wording: "Read the policy wording",
  record_decision: "Recorded a decision",
  pay_claim: "Paid the claim",
};

const PAST: Record<string, string> = {
  decline: "declined",
  refer: "referred",
};

function Facts({ claim }: Readonly<{ claim: Claim }>) {
  return (
    <dl className="facts">
      <div>
        <dt>Customer</dt>
        <dd>{claim.customer_name}</dd>
      </div>
      <div>
        <dt>Type</dt>
        <dd>{label(claim.claim_type)}</dd>
      </div>
      <div>
        <dt>Incident</dt>
        <dd>
          {day(claim.incident_date)}, {claim.incident_location}
        </dd>
      </div>
      <div>
        <dt>Submitted</dt>
        <dd>{day(claim.submitted_on)}</dd>
      </div>
      <div>
        <dt>Claimed</dt>
        <dd className="mono">{money(claim.amount_claimed)}</dd>
      </div>
    </dl>
  );
}

function TheClaim({ claim }: Readonly<{ claim: Claim }>) {
  return (
    <>
      <section className="panel">
        <h2>The customer's story</h2>
        <p className="story">{claim.story}</p>
        <table>
          <tbody>
            {claim.items.map((item) => (
              <tr key={item.description}>
                <td>{item.description}</td>
                <td className="quiet">{label(item.category)}</td>
                <td className="number">{money(item.amount)}</td>
              </tr>
            ))}
            <tr className="total">
              <td>Claimed</td>
              <td />
              <td className="number">{money(claim.amount_claimed)}</td>
            </tr>
          </tbody>
        </table>
      </section>
      <section className="panel">
        <h2>Documents</h2>
        {claim.documents.map((document) => (
          <article className="document" key={document.name}>
            <h3>
              {document.name}{" "}
              <span className="quiet small">{label(document.type)}</span>
            </h3>
            <p>{document.content}</p>
          </article>
        ))}
      </section>
    </>
  );
}

function ThePolicy({
  policy,
  history,
}: Readonly<{ policy?: Policy; history?: PreviousClaim[] }>) {
  if (!policy || !history) return null;
  return (
    <section className="panel">
      <h2>
        Policy <span className="mono quiet small">{policy.policy_id}</span>
      </h2>
      <dl className="facts">
        <div>
          <dt>Plan</dt>
          <dd>{policy.plan.name}</dd>
        </div>
        <div>
          <dt>Add-ons</dt>
          <dd>{policy.add_ons.map((a) => a.name).join(", ") || "None"}</dd>
        </div>
        <div>
          <dt>Trip</dt>
          <dd>
            {policy.trip.destination}, {day(policy.trip.departs_on)} to{" "}
            {day(policy.trip.returns_on)}
          </dd>
        </div>
        <div>
          <dt>Trip cost</dt>
          <dd className="mono">{money(policy.trip.trip_cost)}</dd>
        </div>
        <div>
          <dt>Travelers</dt>
          <dd>{policy.travelers.join(", ")}</dd>
        </div>
      </dl>
      <h3>Earlier claims</h3>
      {history.length === 0 ? (
        <p className="quiet">No earlier claims.</p>
      ) : (
        <ul className="history">
          {history.map((earlier) => (
            <li key={earlier.claim_id}>
              <span className="mono">{earlier.claim_id}</span>{" "}
              {day(earlier.filed_on)}: {earlier.summary}.{" "}
              <span className="quiet">
                {label(earlier.outcome)}, {money(earlier.amount_paid)} paid
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function TheDecision({ claim }: Readonly<{ claim: Claim }>) {
  const decision = claim.decision;
  return (
    <section className="panel">
      <h2>Decision</h2>
      {decision ? (
        <>
          <p className="decision">
            <span className={`badge outcome-${decision.outcome}`}>
              {OUTCOMES[decision.outcome]}
            </span>
            <span className="payout mono">{money(decision.payout)}</span>
          </p>
          <blockquote className="reasons">{decision.reasons}</blockquote>
          <p className="quiet small">
            {decision.policy_section}. Decided at {time(decision.decided_at)}.
          </p>
        </>
      ) : (
        <p className="quiet">No decision yet.</p>
      )}
    </section>
  );
}

function SignOff({
  claim,
  handlers,
  onSigned,
}: Readonly<{ claim: Claim; handlers: Handler[]; onSigned: () => void }>) {
  const signers = handlers.filter((h) => h.can_approve_over_limit);
  const [handlerId, setHandlerId] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const signOff = (event: SyntheticEvent) => {
    event.preventDefault();
    setBusy(true);
    postJson(`/claims/${claim.claim_id}/sign-off`, { handler_id: handlerId })
      .then(onSigned, (failure: unknown) => {
        setError((failure as Error).message);
      })
      .finally(() => {
        setBusy(false);
      });
  };

  return (
    <form className="sign-off" onSubmit={signOff}>
      <p>
        The payout of {money(claim.decision?.payout ?? 0)} waits for a handler's
        sign-off.
      </p>
      <label>
        Signing off as{" "}
        <select
          value={handlerId}
          onChange={(event) => {
            setHandlerId(event.target.value);
          }}
          required
        >
          <option value="">Choose a handler</option>
          {signers.map((h) => (
            <option key={h.handler_id} value={h.handler_id}>
              {h.name}
            </option>
          ))}
        </select>
      </label>
      <button type="submit" disabled={busy || handlerId === ""}>
        Sign off
      </button>
      {error && <p className="alert">{error}</p>}
    </form>
  );
}

function ThePayment({
  claim,
  handlers,
  onSigned,
}: Readonly<{ claim: Claim; handlers: Handler[]; onSigned: () => void }>) {
  const { decision, payment } = claim;
  const signer = handlers.find((h) => h.handler_id === payment?.signed_off_by);
  let body;
  if (payment) {
    body = (
      <p>
        Paid {money(payment.amount)}
        {signer && `, signed off by ${signer.name}`}.{" "}
        <span className="quiet small">At {time(payment.paid_at)}.</span>
      </p>
    );
  } else if (claim.status === "waiting_for_sign_off") {
    body = <SignOff claim={claim} handlers={handlers} onSigned={onSigned} />;
  } else if (decision && decision.outcome !== "approve") {
    body = (
      <p className="quiet">
        No payment: the claim was {PAST[decision.outcome]}.
      </p>
    );
  } else {
    body = <p className="quiet">Not paid yet.</p>;
  }
  return (
    <section className="panel">
      <h2>Payment</h2>
      {body}
    </section>
  );
}

function StepItem({ step }: Readonly<{ step: Step }>) {
  const at = <span className="quiet small">{time(step.recorded_at)}</span>;
  if (step.kind === "reply") {
    return (
      <li className="step">
        <div className="step-head">
          <strong>The agent</strong>
          {at}
        </div>
        <p>{step.content}</p>
      </li>
    );
  }
  if (step.kind === "tool_call") {
    return (
      <li className="step">
        <div className="step-head">
          <strong>{TOOLS[step.name] ?? step.name}</strong>
          {at}
        </div>
        <code>{step.content}</code>
      </li>
    );
  }
  const refused = step.content.startsWith("Refused");
  return (
    <li className="step result">
      <details>
        <summary className={refused ? "alert" : "quiet"}>
          {refused ? step.content : `The answer to ${step.name}`}
        </summary>
        <pre>{step.content}</pre>
      </details>
    </li>
  );
}

export function ClaimPage({ claimId }: Readonly<{ claimId: string }>) {
  const { data: claim, refresh } = usePolling<Claim>(`/claims/${claimId}`);
  const { data: steps } = usePolling<Step[]>(`/claims/${claimId}/steps`);
  const { data: handlers } = usePolling<Handler[]>("/handlers");
  const { data: policy } = usePolling<Policy>(
    claim ? `/policies/${claim.policy_id}` : null,
  );
  const { data: history } = usePolling<PreviousClaim[]>(
    claim ? `/customers/${claim.customer_id}/claims` : null,
  );

  if (!claim) return <p className="quiet">Loading {claimId}…</p>;

  return (
    <>
      <a href="#/">Back to the queue</a>
      <section className="panel claim-head">
        <div className="claim-title">
          <h1 className="mono">{claim.claim_id}</h1>
          <span className={`badge status-${claim.status}`}>
            {STATUSES[claim.status]}
          </span>
        </div>
        <p className="lede">{claim.summary}</p>
        <Facts claim={claim} />
      </section>
      <div className="claim-grid">
        <div>
          <TheClaim claim={claim} />
          <ThePolicy policy={policy} history={history} />
        </div>
        <div>
          <TheDecision claim={claim} />
          <ThePayment
            claim={claim}
            handlers={handlers ?? []}
            onSigned={refresh}
          />
          <section className="panel">
            <h2>The agent's steps</h2>
            {steps?.length ? (
              <ol className="steps">
                {steps.map((step) => (
                  <StepItem key={step.step_id} step={step} />
                ))}
              </ol>
            ) : (
              <p className="quiet">No steps yet.</p>
            )}
          </section>
        </div>
      </div>
    </>
  );
}
