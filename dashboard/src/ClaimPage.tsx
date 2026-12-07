import { useState, type ReactNode, type SyntheticEvent } from "react";
import {
  postJson,
  usePolling,
  type Claim,
  type Handler,
  type Policy,
  type PreviousClaim,
  type Step,
} from "./api";
import {
  OUTCOMES,
  SIGN_OFF_LIMIT,
  STATUSES,
  day,
  label,
  money,
  paying,
  documentName,
  time,
} from "./format";
import { Trace } from "./Trace";
import { Collapse, CopyId, Icon, Split, StatusPill } from "./ui";

const PAST: Record<string, string> = {
  decline: "declined",
  refer: "referred",
};

function initials(name: string): string {
  return name
    .split(" ")
    .map((word) => word[0])
    .join("");
}

function teaser(text: string): string {
  return text.length > 70 ? `${text.slice(0, 70).trimEnd()}…` : text;
}

function Facts({ claim }: Readonly<{ claim: Claim }>) {
  const facts = [
    ["Customer", claim.customer_name],
    ["Type", label(claim.claim_type)],
    ["Incident", `${day(claim.incident_date)} · ${claim.incident_location}`],
    ["Submitted", day(claim.submitted_on)],
    ["Claimed", money(claim.amount_claimed)],
  ];
  return (
    <dl className="facts">
      {facts.map(([name, value]) => (
        <div key={name}>
          <dt>{name}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}

function TheDecision({
  claim,
  policy,
}: Readonly<{ claim: Claim; policy?: Policy }>) {
  const decision = claim.decision;
  if (!decision) {
    return (
      <section className="card decision" aria-label="Agent decision">
        <h2 className="card-label">Agent decision</h2>
        <p className="muted">No decision yet.</p>
      </section>
    );
  }
  return (
    <section className="card decision" aria-label="Agent decision">
      <div className="spread wrap">
        <h2 className="card-label">
          Agent decision ·{" "}
          <span className={`outcome-${decision.outcome}`}>
            {OUTCOMES[decision.outcome]}
          </span>
        </h2>
        <span className="small muted">
          Decided at {time(decision.decided_at)}
        </span>
      </div>
      <div className="payout-hero">
        <span className="payout">{money(decision.payout)}</span>
        <span className="muted">
          {paying(decision.outcome, decision.payout, claim.amount_claimed)}
        </span>
      </div>
      <Split
        paid={decision.payout}
        claimed={claim.amount_claimed}
        extra={
          <>
            <span>
              <span className="swatch" />
              Payout {money(decision.payout)}
            </span>
            {policy && (
              <span>
                <span className="swatch empty" />
                Deductible {money(policy.plan.deductible)}
              </span>
            )}
            <span>Claimed {money(claim.amount_claimed)}</span>
          </>
        }
      />
      <p className="reasons">{decision.reasons}</p>
      <p className="small muted">{decision.policy_section}</p>
    </section>
  );
}

interface Evidence {
  id: string;
  title: string;
  peek: string;
  meta: string;
  body: ReactNode;
}

function evidence(claim: Claim): Evidence[] {
  return [
    {
      id: "story",
      title: "The customer's story",
      peek: teaser(claim.story),
      meta: "",
      body: <p className="line-text">{claim.story}</p>,
    },
    {
      id: "items",
      title: "Line items",
      peek: claim.items.map((item) => item.description).join(", "),
      meta: money(claim.amount_claimed),
      body: claim.items.map((item) => (
        <div className="line-box" key={item.description}>
          <span>
            {item.description}{" "}
            <span className="muted">· {label(item.category)}</span>
          </span>
          <span className="small muted tabular">{money(item.amount)}</span>
        </div>
      )),
    },
    ...claim.documents.map((document) => ({
      id: document.name,
      title: document.name,
      peek: label(document.type),
      meta: "",
      body: <p className="line-box">{document.content}</p>,
    })),
  ];
}

function TheEvidence({ claim }: Readonly<{ claim: Claim }>) {
  const [open, setOpen] = useState<string | null>("story");
  return (
    <section className="card evidence" aria-label="Evidence">
      {evidence(claim).map((panel) => (
        <div className="panel" key={panel.id}>
          <button
            type="button"
            aria-expanded={open === panel.id}
            onClick={() => {
              setOpen(open === panel.id ? null : panel.id);
            }}
          >
            <span className="panel-title">
              <span className="strong nowrap">{panel.title}</span>
              {open !== panel.id && (
                <span className="peek muted">{panel.peek}</span>
              )}
            </span>
            <span className="small muted tabular">{panel.meta}</span>
            <Icon name="chevron" size={18} className="chevron" />
          </button>
          <Collapse open={open === panel.id}>
            <div className="panel-body">{panel.body}</div>
          </Collapse>
        </div>
      ))}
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
  const payout = money(claim.decision?.payout ?? 0);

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
      <fieldset className="handlers">
        <legend>
          <span className="strong">Who approves this payment</span>
          <span className="small muted">
            Your name goes on the audit record as the handler who released the
            money.
          </span>
        </legend>
        <div className="sub handler-list">
          {signers.map((h) => (
            <label key={h.handler_id} className="handler">
              <input
                type="radio"
                name="handler"
                value={h.handler_id}
                checked={handlerId === h.handler_id}
                onChange={() => {
                  setHandlerId(h.handler_id);
                }}
              />
              <span className="avatar">{initials(h.name)}</span>
              <span className="handler-name">
                {h.name}
                <span className="small muted">{h.role}</span>
              </span>
              <Icon name="check" className="tick" />
            </label>
          ))}
        </div>
      </fieldset>
      <button
        type="submit"
        className="primary"
        disabled={busy || handlerId === ""}
      >
        Sign off {payout}
      </button>
      {error && <p className="alert small">{error}</p>}
    </form>
  );
}

function Result({
  tone,
  title,
  caption,
}: Readonly<{
  tone: "approve" | "decline" | "refer";
  title: string;
  caption: string;
}>) {
  const mark = { approve: "check", decline: "close", refer: "right" } as const;
  return (
    <div className={`result result-${tone}`}>
      <span className="result-mark">
        <Icon name={mark[tone]} size={20} className="draw" />
      </span>
      <span className="result-title">{title}</span>
      <span className="small muted">{caption}</span>
    </div>
  );
}

function ThePayment({
  claim,
  handlers,
  onSigned,
}: Readonly<{ claim: Claim; handlers: Handler[]; onSigned: () => void }>) {
  const { decision, payment } = claim;
  const [signedHere, setSignedHere] = useState(false);
  const signer = handlers.find((h) => h.handler_id === payment?.signed_off_by);
  const signing = !payment && claim.status === "waiting_for_sign_off";
  const signed = () => {
    setSignedHere(true);
    onSigned();
  };
  let body;
  if (payment) {
    const by = signer ? `, signed off by ${signer.name}` : "";
    const paid = (
      <Result
        tone="approve"
        title={`${money(payment.amount)} paid`}
        caption={`Paid ${money(payment.amount)}${by}, at ${time(payment.paid_at)}.`}
      />
    );
    // Just signed off here: the form keeps its space, so the card doesn't jump.
    body = signedHere ? (
      <div className="swap">
        <div className="ghost" aria-hidden="true" inert>
          <SignOff claim={claim} handlers={handlers} onSigned={signed} />
        </div>
        {paid}
      </div>
    ) : (
      paid
    );
  } else if (signing) {
    body = <SignOff claim={claim} handlers={handlers} onSigned={signed} />;
  } else if (decision && decision.outcome !== "approve") {
    body = (
      <Result
        tone={decision.outcome}
        title={decision.outcome === "decline" ? "Declined" : "Referred"}
        caption={`No payment: the claim was ${PAST[decision.outcome]}.`}
      />
    );
  } else {
    body = <p className="muted">Not paid yet.</p>;
  }
  return (
    <section className="card payment" aria-label="Payment">
      <div className="title-stack">
        <h2 className="card-label">Payment</h2>
        {(signing || signedHere) && (
          <span className="small muted">
            Over {money(SIGN_OFF_LIMIT)} needs a handler's sign-off
          </span>
        )}
      </div>
      {body}
    </section>
  );
}

function ThePolicy({
  policy,
  history,
}: Readonly<{ policy?: Policy; history?: PreviousClaim[] }>) {
  if (!policy || !history) return null;
  const rows = [
    ["Plan", policy.plan.name],
    ["Deductible", money(policy.plan.deductible)],
    ["Add-ons", policy.add_ons.map((a) => a.name).join(", ") || "None"],
    [
      "Trip",
      `${policy.trip.destination} · ${day(policy.trip.departs_on)} to ${day(policy.trip.returns_on)}`,
    ],
    ["Trip cost", money(policy.trip.trip_cost)],
    ["Travelers", policy.travelers.join(", ")],
    ["Earlier claims", history.length === 0 ? "None" : String(history.length)],
  ];
  return (
    <section className="card policy" aria-label="Policy">
      <div className="spread">
        <h2 className="card-label">Policy</h2>
        <span className="mono small muted">{policy.policy_id}</span>
      </div>
      <dl className="kv">
        {rows.map(([name, value]) => (
          <div key={name}>
            <dt>{name}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      {history.length > 0 && (
        <ul className="history">
          {history.map((earlier) => (
            <li key={earlier.claim_id} className="line-box">
              <span>
                <span className="mono small muted">{earlier.claim_id}</span>{" "}
                {earlier.summary}
              </span>
              <span className="small muted tabular">
                {day(earlier.filed_on)} · {label(earlier.outcome)},{" "}
                {money(earlier.amount_paid)} paid
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/** The sections the agent read, from its read_section calls and their answers. */
function sectionsRead(
  steps: Step[],
): { key: string; source: string; heading: string }[] {
  const calls = steps.filter(
    (s) => s.kind === "tool_call" && s.name === "read_section",
  );
  const answers = steps.filter(
    (s) => s.kind === "tool_result" && s.name === "read_section",
  );
  const read = calls.flatMap((call, i) => {
    const heading = /^## (.+)$/m.exec(answers.at(i)?.content ?? "");
    return heading
      ? [
          {
            key: call.content,
            source: documentName(call.content),
            heading: heading[1],
          },
        ]
      : [];
  });
  return read.filter((r, i) => read.findIndex((o) => o.key === r.key) === i);
}

function TheReading({ steps }: Readonly<{ steps: Step[] }>) {
  const read = sectionsRead(steps);
  return (
    <section className="card policy reading" aria-label="What the agent read">
      <div className="spread">
        <h2 className="card-label">What the agent read</h2>
        <span className="small muted tabular">
          {read.length} section{read.length === 1 ? "" : "s"}
        </span>
      </div>
      {read.length === 0 ? (
        <p className="muted">Nothing yet.</p>
      ) : (
        <ul className="history">
          {read.map((r) => (
            <li key={r.key} className="line-box">
              <span>{r.heading}</span>
              <span className="small muted">{r.source}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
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

  if (!claim) return <p className="muted">Loading {claimId}…</p>;

  return (
    <div className="claim-page">
      <nav className="crumbs" aria-label="Breadcrumb">
        <a className="round" href="#/" aria-label="Back to the queue">
          <Icon name="left" size={18} />
        </a>
        <a href="#/">Queue</a>
        <span aria-hidden="true">/</span>
        <span className="ink">{STATUSES[claim.status]}</span>
      </nav>
      <div className="claim-layout">
        <div className="claim-main">
          <section className="claim-head" aria-label="Claim">
            <div className="claim-title">
              <CopyId id={claim.claim_id} />
              <StatusPill status={claim.status} />
            </div>
            <h1>{claim.summary}</h1>
            <Facts claim={claim} />
          </section>
          <TheDecision claim={claim} policy={policy} />
          <TheEvidence claim={claim} />
          <Trace claimId={claim.claim_id} steps={steps ?? []} />
        </div>
        <aside className="claim-aside">
          <ThePayment
            claim={claim}
            handlers={handlers ?? []}
            onSigned={refresh}
          />
          <ThePolicy policy={policy} history={history} />
          <TheReading steps={steps ?? []} />
        </aside>
      </div>
    </div>
  );
}
