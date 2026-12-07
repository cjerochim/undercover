import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import type { Step } from "./api";
import { section, time } from "./format";
import { Collapse, CopyButton, Icon } from "./ui";

const TOOLS: Record<string, string> = {
  get_claim: "Read the claim",
  get_policy: "Read the policy",
  get_claim_history: "Read the claim history",
  list_sections: "Listed the sections",
  read_section: "Read a section",
  record_decision: "Recorded a decision",
  pay_claim: "Paid the claim",
};

/** A tool call with the answer it got, or one of the agent's replies. */
interface Entry {
  id: number;
  kind: "tool" | "reply" | "error";
  name: string;
  call?: string;
  answer?: string;
  said?: string;
  at: string;
}

const KINDS: Record<Step["kind"], Entry["kind"]> = {
  tool_call: "tool",
  tool_result: "tool",
  reply: "reply",
  error: "error",
};

function refused(entry: Entry): boolean {
  return (
    entry.kind === "error" || (entry.answer?.startsWith("Refused") ?? false)
  );
}

/** Pairs each tool result with the call before it that has the same name. */
function entries(steps: Step[]): Entry[] {
  const list: Entry[] = [];
  for (const step of steps) {
    const waiting = list.findLast(
      (e) =>
        e.kind === "tool" && e.name === step.name && e.answer === undefined,
    );
    if (step.kind === "tool_result" && waiting) {
      waiting.answer = step.content;
      continue;
    }
    list.push({
      id: step.step_id,
      kind: KINDS[step.kind],
      name: step.name,
      call: step.kind === "tool_call" ? step.content : undefined,
      answer: step.kind === "tool_result" ? step.content : undefined,
      said:
        step.kind === "reply" || step.kind === "error"
          ? step.content
          : undefined,
      at: step.recorded_at,
    });
  }
  return list;
}

/** The agent writes Markdown bold, such as **$420**; show it as bold. */
function bolded(text: string): ReactNode[] {
  return text
    .split(/\*\*(.+?)\*\*/)
    .map((part, i) => (i % 2 ? <strong key={i}>{part}</strong> : part));
}

function title(entry: Entry): string {
  if (entry.kind === "error") return "The claim failed";
  const name =
    entry.name === "read_section" && entry.call
      ? `Read ${section(entry.call)}`
      : (TOOLS[entry.name] ?? entry.name);
  return refused(entry) ? `Refused: ${name}` : name;
}

function seconds(from: string, to: string): string {
  const s = Math.round((Date.parse(to) - Date.parse(from)) / 1000);
  return `${String(s)} second${s === 1 ? "" : "s"}`;
}

function ToolStep({
  entry,
  open,
  toggle,
}: Readonly<{ entry: Entry; open: boolean; toggle: () => void }>) {
  return (
    <li className="trace-step">
      <span className="rail">
        <span className="node" />
      </span>
      <div className={open ? "trace-card open" : "trace-card"}>
        <button type="button" aria-expanded={open} onClick={toggle}>
          <span className="trace-name">
            <span className={refused(entry) ? "strong alert" : "strong"}>
              {title(entry)}
            </span>
            <span className="mono small muted">{entry.name}</span>
          </span>
          <span className="mono tiny muted">{time(entry.at)}</span>
          <Icon name="chevron" className="chevron" />
        </button>
        <Collapse open={open}>
          <div className="trace-body">
            <span className="pre-head">
              <span className="overline">Arguments</span>
              {entry.call && (
                <CopyButton
                  text={entry.call}
                  label={`the arguments to ${entry.name}`}
                />
              )}
            </span>
            <pre className="mono">{entry.call ?? "Not recorded"}</pre>
            <span className="pre-head">
              <span className="overline">Response</span>
              {entry.answer && (
                <CopyButton
                  text={entry.answer}
                  label={`the response from ${entry.name}`}
                />
              )}
            </span>
            <pre className={refused(entry) ? "mono alert" : "mono muted"}>
              {entry.answer ?? "Waiting for the answer"}
            </pre>
          </div>
        </Collapse>
      </div>
    </li>
  );
}

function Drawer({
  claimId,
  list,
  open,
  step,
  setStep,
  close,
}: Readonly<{
  claimId: string;
  list: Entry[];
  open: boolean;
  step: number | null;
  setStep: (step: number | null) => void;
  close: () => void;
}>) {
  const closer = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!open) return;
    closer.current?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") close();
    };
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
    };
  }, [open, close]);

  return (
    <>
      <div className={open ? "scrim open" : "scrim"} aria-hidden="true" />
      <div
        className={open ? "drawer open" : "drawer"}
        role="dialog"
        aria-modal="true"
        aria-label={`Agent trace for ${claimId}`}
        inert={!open}
      >
        <div className="drawer-head">
          <div>
            <span className="mono small muted">{claimId}</span>
            <h2>Agent trace</h2>
          </div>
          <CopyButton
            text={JSON.stringify(list, null, 2)}
            label="the full trace"
            className="button"
          >
            Copy trace
          </CopyButton>
          <button
            ref={closer}
            type="button"
            className="round"
            aria-label="Close the trace"
            onClick={close}
          >
            <Icon name="close" size={18} />
          </button>
        </div>
        <ol className="trace-steps">
          {list.map((entry) =>
            entry.kind === "reply" || entry.kind === "error" ? (
              <li key={entry.id} className="reply card">
                <span
                  className={
                    entry.kind === "error" ? "small alert" : "small muted"
                  }
                >
                  {entry.kind === "error" ? "The claim failed" : "The agent"} ·{" "}
                  {time(entry.at)}
                </span>
                <p>{bolded(entry.said ?? "")}</p>
              </li>
            ) : (
              <ToolStep
                key={entry.id}
                entry={entry}
                open={step === entry.id}
                toggle={() => {
                  setStep(step === entry.id ? null : entry.id);
                }}
              />
            ),
          )}
        </ol>
      </div>
    </>
  );
}

export function Trace({
  claimId,
  steps,
}: Readonly<{ claimId: string; steps: Step[] }>) {
  const [open, setOpen] = useState(false);
  const [step, setStep] = useState<number | null>(null);
  const list = entries(steps);
  const tools = list.filter((e) => e.kind !== "reply");
  const calls = tools.filter((e) => e.kind === "tool").length;
  const close = useCallback(() => {
    setOpen(false);
  }, []);

  return (
    <section className="card trace" aria-label="Agent trace">
      <div className="spread wrap">
        <div className="title-stack">
          <h2 className="card-title">Agent trace</h2>
          {steps.length > 0 && (
            <span className="small muted tabular">
              {calls} tool call{calls === 1 ? "" : "s"} ·{" "}
              {seconds(
                steps[0].recorded_at,
                steps[steps.length - 1].recorded_at,
              )}{" "}
              · {time(steps[0].recorded_at)} to{" "}
              {time(steps[steps.length - 1].recorded_at)}
            </span>
          )}
        </div>
        {steps.length > 0 && (
          <button
            type="button"
            className="button"
            aria-haspopup="dialog"
            onClick={() => {
              setOpen(true);
            }}
          >
            Open full trace
            <Icon name="right" size={14} />
          </button>
        )}
      </div>
      {steps.length === 0 ? (
        <p className="muted">No steps yet.</p>
      ) : (
        <>
          <ol className="timeline">
            {tools.map((entry, i) => (
              <li
                key={entry.id}
                className={i === tools.length - 1 ? "last" : ""}
              >
                <span className="track">
                  <span className="node" />
                  <span className="link" />
                </span>
                <button
                  type="button"
                  onClick={() => {
                    setStep(entry.id);
                    setOpen(true);
                  }}
                >
                  <span className={refused(entry) ? "strong alert" : "strong"}>
                    {title(entry)}
                  </span>
                  <span className="mono tiny muted">{time(entry.at)}</span>
                </button>
              </li>
            ))}
          </ol>
        </>
      )}
      <Drawer
        claimId={claimId}
        list={list}
        open={open}
        step={step}
        setStep={setStep}
        close={close}
      />
    </section>
  );
}
