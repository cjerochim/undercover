import { useEffect, useRef, useState } from "react";
import { usePolling, type ClaimSummary, type Status } from "./api";
import {
  OUTCOMES,
  SIGN_OFF_LIMIT,
  STATUSES,
  day,
  dollarsAndCents,
  label,
  money,
  paying,
} from "./format";
import { RunCard } from "./Run";
import { Collapse, CopyId, Icon, Split, StatusPill } from "./ui";

const ORDER: Status[] = [
  "waiting",
  "in_progress",
  "waiting_for_sign_off",
  "needs_handler",
  "decided",
];

const SHORT: Record<Status, string> = {
  ...STATUSES,
  waiting_for_sign_off: "Sign-off",
  needs_handler: "Needs handler",
};

type Filter = Status | "all";

interface FilterProps {
  claims: ClaimSummary[];
  filter: Filter;
  setFilter: (filter: Filter) => void;
}

function count(claims: ClaimSummary[], status: Status): number {
  return claims.filter((c) => c.status === status).length;
}

function plural(n: number, one: string, many: string): string {
  return `${String(n)} ${n === 1 ? one : many}`;
}

function NeedsYou({ claims }: Readonly<{ claims: ClaimSummary[] }>) {
  const signOffs = claims.filter((c) => c.status === "waiting_for_sign_off");
  const total = signOffs.reduce((sum, c) => sum + (c.payout ?? 0), 0);
  return (
    <section className="card hero">
      <div className="hero-text">
        <span className="eyebrow">
          <span className="dot" />
          Needs you today
        </span>
        {signOffs.length > 0 ? (
          <>
            <h1>
              {plural(signOffs.length, "payout is", "payouts are")} waiting for{" "}
              <span className="nowrap">your sign-off</span>
            </h1>
            <p className="muted">
              {money(total)} in total. Each is over the {money(SIGN_OFF_LIMIT)}{" "}
              limit the agent can release alone.
            </p>
          </>
        ) : (
          <>
            <h1>
              Nothing is waiting for{" "}
              <span className="nowrap">your sign-off</span>
            </h1>
            <p className="muted">
              The agent pays up to {money(SIGN_OFF_LIMIT)} on its own. Larger
              payouts land here for a handler.
            </p>
          </>
        )}
      </div>
      {signOffs.length > 0 && (
        <div className="hero-list">
          <ul className="sub">
            {signOffs.map((c) => (
              <li key={c.claim_id}>
                <a href={`#/claims/${c.claim_id}`}>
                  <span className="mono muted">{c.claim_id}</span>
                  <span className="ellipsis">
                    {c.customer_name}{" "}
                    <span className="muted">· {label(c.claim_type)}</span>
                  </span>
                  <span className="tabular strong">{money(c.payout ?? 0)}</span>
                  <Icon name="right" className="muted" />
                </a>
              </li>
            ))}
          </ul>
          <a className="text-link" href={`#/claims/${signOffs[0].claim_id}`}>
            Start with {signOffs[0].claim_id}
            <Icon name="arrow" />
          </a>
        </div>
      )}
    </section>
  );
}

function Cell({
  claim,
  filter,
}: Readonly<{ claim: ClaimSummary; filter: Filter }>) {
  const dim = filter !== "all" && claim.status !== filter;
  const hit = filter !== "all" && !dim;
  return (
    <span
      className={`cell status-${claim.status}${dim ? " dim" : ""}${hit ? " hit" : ""}`}
    />
  );
}

function QueueCard({ claims, filter, setFilter }: Readonly<FilterProps>) {
  const needYou =
    count(claims, "waiting_for_sign_off") + count(claims, "needs_handler");
  const counts = ORDER.map(
    (s) => `${String(count(claims, s))} ${STATUSES[s].toLowerCase()}`,
  );
  return (
    <section className="card queue-card">
      <div className="spread">
        <h2 className="card-title">Queue</h2>
        <span className="muted small">Each square is a claim</span>
      </div>
      <div className="figure">
        <span className="big-number">{claims.length}</span>
        <span className="muted small">
          claims · {needYou} need{needYou === 1 ? "s" : ""} you
        </span>
      </div>
      <div
        className="waffle"
        role="img"
        aria-label={`${plural(claims.length, "claim", "claims")}: ${counts.join(", ")}`}
      >
        {claims.map((c) => (
          <Cell key={c.claim_id} claim={c} filter={filter} />
        ))}
      </div>
      <div className="stages" role="group" aria-label="Filter by stage">
        {ORDER.map((status) => {
          const n = count(claims, status);
          return (
            <button
              key={status}
              type="button"
              className={`stage status-${status}`}
              aria-pressed={filter === status}
              disabled={n === 0}
              onClick={() => {
                setFilter(filter === status ? "all" : status);
              }}
            >
              <span className="stage-bar" />
              <span className="stage-count">{n}</span>
              <span className="stage-label">{SHORT[status]}</span>
            </button>
          );
        })}
      </div>
    </section>
  );
}

function Decisions({ claims }: Readonly<{ claims: ClaimSummary[] }>) {
  const decided = claims.filter((c) => c.status === "decided");
  const approved = decided.filter((c) => c.outcome === "approve");
  const total = approved.reduce((sum, c) => sum + (c.payout ?? 0), 0);
  const [whole, cents] = dollarsAndCents(total);
  const outcomes = (["approve", "decline", "refer"] as const).map((o) => ({
    outcome: o,
    n: decided.filter((c) => c.outcome === o).length,
  }));
  return (
    <section className="card decisions">
      <div>
        <h2 className="card-title">Decisions</h2>
        <span className="small faint tabular">
          {plural(decided.length, "claim", "claims")} decided
        </span>
      </div>
      <div className="figure-stack">
        <span className="big-number">
          {whole}
          <span className="cents">{cents}</span>
        </span>
        <span className="small faint tabular">
          approved across {plural(approved.length, "claim", "claims")}
        </span>
      </div>
      <div className="split">
        <div className="outcome-bar">
          {outcomes.map(({ outcome, n }) => (
            <span
              key={outcome}
              className={`share-${outcome}`}
              style={{ flexGrow: n }}
            />
          ))}
        </div>
        <div className="spread small faint tabular">
          {outcomes.map(({ outcome, n }) => (
            <span key={outcome}>
              {OUTCOMES[outcome]} {n}
            </span>
          ))}
        </div>
      </div>
    </section>
  );
}

function ClaimRow({
  claim,
  open,
  toggle,
}: Readonly<{ claim: ClaimSummary; open: boolean; toggle: () => void }>) {
  const decided = claim.outcome !== null && claim.payout !== null;
  const notPaid = claim.amount_claimed - (claim.payout ?? 0);
  return (
    <li className={open ? "claim-row open" : "claim-row"}>
      <div className="row-face">
        <button
          type="button"
          className="row-toggle"
          aria-expanded={open}
          aria-label={`${open ? "Collapse" : "Expand"} ${claim.claim_id}`}
          onClick={toggle}
        />
        <div className="row-grid">
          <span className="row-claim">
            <CopyId id={claim.claim_id} />
            <span className="row-text">
              <span className="row-title">{claim.summary}</span>
              <span className="row-meta muted">
                <span className="ink">{claim.customer_name}</span>
                <span aria-hidden="true"> · </span>
                Submitted {day(claim.submitted_on)}
              </span>
            </span>
          </span>
          <span className="row-chips">
            <span className="chip">{label(claim.claim_type)}</span>
            <span className="chip">{label(claim.plan)}</span>
          </span>
          <span className="number">{money(claim.amount_claimed)}</span>
          <span>
            <StatusPill status={claim.status} />
          </span>
          <span className="row-payout">
            <span className="number strong">
              {decided ? money(claim.payout ?? 0) : "—"}
            </span>
            {claim.outcome && (
              <span className={`small outcome-${claim.outcome}`}>
                {OUTCOMES[claim.outcome]}
              </span>
            )}
          </span>
          <span className="row-chevron" aria-hidden="true">
            <Icon name="chevron" size={18} className="chevron" />
          </span>
        </div>
      </div>
      <Collapse open={open}>
        <div className="row-detail">
          <div className="detail-tile">
            <span className="small muted">Submitted</span>
            <span>{day(claim.submitted_on)}</span>
          </div>
          <div className="detail-tile wide">
            <span className="strong">
              {paying(claim.outcome, claim.payout, claim.amount_claimed)}
            </span>
            <Split
              paid={claim.payout ?? 0}
              claimed={claim.amount_claimed}
              extra={
                <>
                  <span>
                    <span className="swatch" />
                    Payout {decided ? money(claim.payout ?? 0) : "—"}
                  </span>
                  <span>
                    <span className="swatch empty" />
                    Not paid {decided ? money(notPaid) : "—"}
                  </span>
                  <span>Claimed {money(claim.amount_claimed)}</span>
                </>
              }
            />
          </div>
          <a className="open-claim" href={`#/claims/${claim.claim_id}`}>
            Open {claim.claim_id}
            <Icon name="arrow" size={18} />
          </a>
        </div>
      </Collapse>
    </li>
  );
}

function matches(claim: ClaimSummary, words: string): boolean {
  const text = [
    claim.claim_id,
    claim.customer_name,
    label(claim.claim_type),
    claim.summary,
  ]
    .join(" ")
    .toLowerCase();
  return text.includes(words.trim().toLowerCase());
}

function Search({
  words,
  setWords,
}: Readonly<{ words: string; setWords: (words: string) => void }>) {
  const [open, setOpen] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (open) input.current?.focus();
  }, [open]);
  return (
    <div className={open ? "search open" : "search"} role="search">
      <button
        type="button"
        className="search-icon"
        aria-label="Search claims"
        aria-expanded={open}
        onClick={() => {
          setOpen(true);
        }}
      >
        <Icon name="search" size={17} />
      </button>
      <input
        type="search"
        aria-label="Search claims or customers"
        placeholder="Claim, customer or type"
        tabIndex={open ? 0 : -1}
        value={words}
        ref={input}
        onChange={(event) => {
          setWords(event.target.value);
        }}
      />
      <button
        type="button"
        className="search-icon"
        aria-label="Close search"
        tabIndex={open ? 0 : -1}
        onClick={() => {
          setOpen(false);
          setWords("");
        }}
      >
        <Icon name="close" size={14} />
      </button>
    </div>
  );
}

function ClaimsList({ claims, filter, setFilter }: Readonly<FilterProps>) {
  const [words, setWords] = useState("");
  const [open, setOpen] = useState<string | null>(null);
  const [stuck, setStuck] = useState(false);
  const top = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!top.current) return;
    // The header is stuck once the point just above it has scrolled off the top.
    const observer = new IntersectionObserver(([edge]) => {
      setStuck(!edge.isIntersecting && edge.boundingClientRect.top < 0);
    });
    observer.observe(top.current);
    return () => {
      observer.disconnect();
    };
  }, []);
  const shown = claims.filter(
    (c) => (filter === "all" || c.status === filter) && matches(c, words),
  );
  const segments: Filter[] = ["all", ...ORDER];
  let empty = "No claims match your search.";
  if (filter !== "all" && words.trim() === "") {
    empty = `No claims are ${STATUSES[filter].toLowerCase()} right now.`;
  }

  return (
    <section className="card claims">
      <div ref={top} aria-hidden="true" />
      <div className={stuck ? "claims-head stuck" : "claims-head"}>
        <h2>Claims</h2>
        <div className="claims-tools">
          <Search words={words} setWords={setWords} />
          <div className="segments" role="group" aria-label="Filter claims">
            {segments.map((s) => (
              <button
                key={s}
                type="button"
                aria-pressed={filter === s}
                onClick={() => {
                  setFilter(s);
                }}
              >
                {s === "all" ? "All" : SHORT[s]}{" "}
                <span className="faint tabular">
                  {s === "all" ? claims.length : count(claims, s)}
                </span>
              </button>
            ))}
          </div>
        </div>
      </div>
      <div className="claims-scroll">
        <div className="row-grid row-labels" aria-hidden="true">
          <span>Claim</span>
          <span>Cover</span>
          <span className="number">Claimed</span>
          <span>Status</span>
          <span className="number">Payout</span>
          <span />
        </div>
        <ul className="claim-rows">
          {shown.map((claim) => (
            <ClaimRow
              key={claim.claim_id}
              claim={claim}
              open={open === claim.claim_id}
              toggle={() => {
                setOpen(open === claim.claim_id ? null : claim.claim_id);
              }}
            />
          ))}
        </ul>
        {shown.length === 0 && <p className="empty-note">{empty}</p>}
      </div>
    </section>
  );
}

export function Queue() {
  const { data: claims, failed } = usePolling<ClaimSummary[]>("/claims");
  const [filter, setFilter] = useState<Filter>("all");

  if (!claims) {
    return (
      <p className="muted">
        {failed ? "Can't reach the backend." : "Loading the queue…"}
      </p>
    );
  }

  return (
    <div className="stack">
      <div className="bento">
        <NeedsYou claims={claims} />
        <QueueCard claims={claims} filter={filter} setFilter={setFilter} />
        <Decisions claims={claims} />
      </div>
      <RunCard />
      <ClaimsList claims={claims} filter={filter} setFilter={setFilter} />
    </div>
  );
}
