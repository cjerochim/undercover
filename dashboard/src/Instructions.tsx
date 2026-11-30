import { usePolling, type Text } from "./api";

export function Instructions() {
  const { data } = usePolling<Text>("/agent/instructions");

  return (
    <div className="stack">
      <section className="card page-intro">
        <h1>Agent instructions</h1>
        <p className="muted">
          What the UnderCover Agent works from on every claim. Read only.
        </p>
      </section>
      <section className="card">
        <pre className="instructions">{data?.text ?? "Loading…"}</pre>
      </section>
    </div>
  );
}
