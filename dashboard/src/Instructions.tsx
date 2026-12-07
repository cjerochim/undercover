import { usePolling, type Instructions as Texts } from "./api";

export function Instructions() {
  const { data } = usePolling<Texts>("/agent/instructions");
  const parts = [
    { title: "Running the queue", text: data?.queue },
    { title: "Working a claim", text: data?.claim },
  ];

  return (
    <div className="stack">
      <section className="card page-intro">
        <h1>Agent instructions</h1>
        <p className="muted">
          What the UnderCover Agent works from: one set for running the queue,
          and one for each claim it hands to a claim agent. Read only.
        </p>
      </section>
      {parts.map(({ title, text }) => (
        <section key={title} className="card page-intro" aria-label={title}>
          <h2 className="card-title">{title}</h2>
          <pre className="instructions">{text ?? "Loading…"}</pre>
        </section>
      ))}
    </div>
  );
}
