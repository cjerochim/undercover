import type { ReactNode } from "react";
import { usePolling, type Run } from "./api";
import { RUN_STATUSES, TODO_STATUSES, time } from "./format";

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

export function RunCard() {
  const { data: run } = usePolling<Run | null>("/runs/latest");
  if (run === undefined) return null;
  if (run === null) {
    return (
      <section className="card run" aria-label="Agent run">
        <h2 className="card-title">Agent run</h2>
        <p className="muted">
          No run yet. Start one with{" "}
          <span className="mono">uv run -m agent --cap 5</span>.
        </p>
      </section>
    );
  }

  const done = run.todos.filter(
    (t) => t.status !== "pending" && t.status !== "in_progress",
  ).length;
  const share = run.todos.length
    ? Math.round((done / run.todos.length) * 100)
    : 0;
  return (
    <section className="card run" aria-label="Agent run">
      <div className="spread wrap">
        <div className="title-stack">
          <h2 className="card-title">Agent run</h2>
          <span className="small muted tabular">
            {RUN_STATUSES[run.status]} · capped at {run.cap} claim
            {run.cap === 1 ? "" : "s"} · started {time(run.started_at)}
          </span>
        </div>
        <span className="small muted tabular">
          {done} of {run.todos.length} done
        </span>
      </div>
      <div className="bar">
        <div className="bar-fill" style={{ width: `${String(share)}%` }} />
      </div>
      {run.todos.length === 0 ? (
        <p className="muted">The agent is planning its run.</p>
      ) : (
        <ol className="todos sub" aria-label="To-do list">
          {run.todos.map((todo, i) => (
            <li key={i} className={`todo-${todo.status}`}>
              <span className="todo-text">{linked(todo.content)}</span>
              <span className={`pill todo-${todo.status}`}>
                <span className="dot" />
                {TODO_STATUSES[todo.status]}
              </span>
            </li>
          ))}
        </ol>
      )}
      {run.summary && <p>{run.summary}</p>}
    </section>
  );
}
