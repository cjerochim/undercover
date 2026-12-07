import { useState, type CSSProperties, type ReactNode } from "react";
import { usePolling, type Run, type Todo } from "./api";
import { RUN_STATUSES, TODO_STATUSES, time } from "./format";
import { Collapse, Icon } from "./ui";

/** Turns each claim id in a to-do into a link to its claim. */
function linked(text: string): ReactNode[] {
  return text.split(/(CLM-\d+)/).map((part, i) =>
    i % 2 ? (
      <a key={i} className="mono" href={`#/claims/${part}`}>
        {part}
      </a>
    ) : (
      part
    ),
  );
}

/** Where the run stands in a few words, such as "Running · Work CLM-1013". */
function status(run: Run): string {
  if (run.status !== "running") return RUN_STATUSES[run.status];
  const current =
    run.todos.find((t) => t.status === "in_progress") ??
    run.todos.find((t) => t.status === "pending");
  return `Running · ${current ? current.content : "planning the run"}`;
}

/** The bar's one line. It's drawn twice: on the track, and inverted on the fill. */
function Line({ run, done }: Readonly<{ run: Run; done: number }>) {
  return (
    <span className="run-line">
      <span className="strong">Agent run</span>
      <span className="run-status">{status(run)}</span>
      <span className="tabular">
        {done} of {run.todos.length} done
      </span>
      <Icon name="chevron" size={18} className="chevron" />
    </span>
  );
}

function Todos({ todos }: Readonly<{ todos: Todo[] }>) {
  return (
    <ol className="todos sub" aria-label="To-do list">
      {todos.map((todo, i) => (
        <li key={i} className={`todo-${todo.status}`}>
          <span className="todo-text">{linked(todo.content)}</span>
          <span className={`pill todo-${todo.status}`}>
            <span className="dot" />
            {TODO_STATUSES[todo.status]}
          </span>
        </li>
      ))}
    </ol>
  );
}

export function RunCard() {
  const { data: run } = usePolling<Run | null>("/runs/latest");
  const [open, setOpen] = useState(false);
  if (run === undefined) return null;
  if (run === null) {
    return (
      <section className="card run run-empty" aria-label="Agent run">
        <h2 className="card-title">Agent run</h2>
        <p className="muted">
          No run yet. Start one with{" "}
          <span className="mono">uv run -m agent --cap 5</span>.
        </p>
      </section>
    );
  }

  const done = run.todos.filter(
    (t) => t.status === "done" || t.status === "left_for_handler",
  ).length;
  const share = run.todos.length
    ? Math.round((done / run.todos.length) * 100)
    : 0;
  return (
    <section className="card run" aria-label="Agent run">
      <button
        type="button"
        className="run-bar"
        aria-expanded={open}
        style={{ "--share": `${String(share)}%` } as CSSProperties}
        onClick={() => {
          setOpen(!open);
        }}
      >
        <Line run={run} done={done} />
        <span className="run-fill" aria-hidden="true">
          <Line run={run} done={done} />
        </span>
      </button>
      <Collapse open={open}>
        <div className="run-detail">
          <p className="small muted tabular">
            {RUN_STATUSES[run.status]} · capped at {run.cap} claim
            {run.cap === 1 ? "" : "s"} · started {time(run.started_at)}
          </p>
          {run.todos.length === 0 ? (
            <p className="muted">The agent is planning its run.</p>
          ) : (
            <Todos todos={run.todos} />
          )}
          {run.summary && (
            <div className="run-summary">
              <h3 className="card-label">Summary</h3>
              <p>{run.summary}</p>
            </div>
          )}
        </div>
      </Collapse>
    </section>
  );
}
