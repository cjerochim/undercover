import { useEffect, useState } from "react";

export function App() {
  const [status, setStatus] = useState("checking");

  useEffect(() => {
    void fetch("/api/v1/health")
      .then((response) => (response.ok ? "up" : "down"))
      .catch(() => "down")
      .then(setStatus);
  }, []);

  return (
    <main>
      <h1>UnderCover</h1>
      <p>Backend: {status}</p>
    </main>
  );
}
