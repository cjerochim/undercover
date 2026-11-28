import { usePolling, type Text } from "./api";

export function Instructions() {
  const { data } = usePolling<Text>("/agent/instructions");

  return (
    <>
      <h1>Agent instructions</h1>
      <p className="quiet">
        What the UnderCover Agent works from on every claim. Read only.
      </p>
      <section className="panel">
        <pre className="instructions">{data?.text ?? "Loading…"}</pre>
      </section>
    </>
  );
}
