import { useState, type ReactNode } from "react";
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

function Todos({ todos, label }: Readonly<{ todos: Todo[]; label: string }>) {
  return (
    <ol className="todos sub" aria-label={label}>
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

/** While the run works: the to-do in progress, or the next one. After it: the summary. */
function Now({ run, open }: Readonly<{ run: Run; open: boolean }>) {
  if (run.status !== "running") {
    return <p>{run.summary || "The run stopped before it finished."}</p>;
  }
  const current =
    run.todos.find((t) => t.status === "in_progress") ??
    run.todos.find((t) => t.status === "pending");
  if (!current) return <p className="muted">The agent is planning its run.</p>;
  return open ? null : <Todos todos={[current]} label="Current to-do" />;
}

export function RunCard() {
  const { data: run } = usePolling<Run | null>("/runs/latest");
  const [open, setOpen] = useState(false);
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
    (t) => t.status === "done" || t.status === "left_for_handler",
  ).length;
  const share = run.todos.length
    ? Math.round((done / run.todos.length) * 100)
    : 0;
  return (
    <section className="card run" aria-label="Agent run">
      <button
        type="button"
        className="run-toggle"
        aria-expanded={open}
        disabled={run.todos.length === 0}
        onClick={() => {
          setOpen(!open);
        }}
      >
        <span className="title-stack">
          <span className="card-title">Agent run</span>
          <span className="small muted tabular">
            {RUN_STATUSES[run.status]} · capped at {run.cap} claim
            {run.cap === 1 ? "" : "s"} · started {time(run.started_at)}
          </span>
        </span>
        <span className="small muted tabular">
          {done} of {run.todos.length} done
        </span>
        <Icon name="chevron" size={18} className="chevron" />
      </button>
      <div className="bar">
        <div className="bar-fill" style={{ width: `${String(share)}%` }} />
      </div>
      <Now run={run} open={open} />
      <Collapse open={open}>
        <Todos todos={run.todos} label="To-do list" />
      </Collapse>
    </section>
  );
}
