import { useEffect, useState } from "react";
import { usePolling } from "./api";
import { ClaimPage } from "./ClaimPage";
import { Instructions } from "./Instructions";
import { Queue } from "./Queue";
import { Icon } from "./ui";

type Theme = "light" | "dark";

const STORED = "undercover-theme";

function systemTheme(): Theme {
  return window.matchMedia("(prefers-color-scheme: dark)").matches
    ? "dark"
    : "light";
}

function storedTheme(): Theme | null {
  const value = localStorage.getItem(STORED);
  return value === "light" || value === "dark" ? value : null;
}

/** Follows the system until the handler picks a theme, then remembers it. */
function useTheme(): [Theme, () => void] {
  const [chosen, setChosen] = useState(storedTheme);
  const [system, setSystem] = useState(systemTheme);
  const theme = chosen ?? system;

  useEffect(() => {
    const query = window.matchMedia("(prefers-color-scheme: dark)");
    const follow = () => {
      setSystem(systemTheme());
    };
    query.addEventListener("change", follow);
    return () => {
      query.removeEventListener("change", follow);
    };
  }, []);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);

  const toggle = () => {
    const next = theme === "dark" ? "light" : "dark";
    localStorage.setItem(STORED, next);
    setChosen(next);
  };
  return [theme, toggle];
}

function useHash(): string {
  const [hash, setHash] = useState(window.location.hash);
  useEffect(() => {
    const follow = () => {
      setHash(window.location.hash);
    };
    window.addEventListener("hashchange", follow);
    return () => {
      window.removeEventListener("hashchange", follow);
    };
  }, []);
  return hash;
}

function Page({ hash }: Readonly<{ hash: string }>) {
  const claim = /^#\/claims\/(.+)$/.exec(hash);
  if (claim) return <ClaimPage key={claim[1]} claimId={claim[1]} />;
  if (hash === "#/instructions") return <Instructions />;
  return <Queue />;
}

export function App() {
  const hash = useHash();
  const [theme, toggleTheme] = useTheme();
  const health = usePolling<{ status: string }>("/health");
  const onInstructions = hash === "#/instructions";
  let backend = "Checking the backend";
  let healthClass = "health";
  if (health.failed) {
    backend = "Backend down";
    healthClass = "health down";
  } else if (health.data) {
    backend = "Backend up";
    healthClass = "health up";
  }

  return (
    <div className="shell">
      <header className="topbar">
        <div className="topbar-left">
          <a className="brand" href="#/">
            <span className="brand-mark">
              <Icon name="shield" />
            </span>
            UnderCover
          </a>
          <nav className="nav">
            <a href="#/" aria-current={onInstructions ? undefined : "page"}>
              Queue
            </a>
            <a
              href="#/instructions"
              aria-current={onInstructions ? "page" : undefined}
            >
              Agent instructions
            </a>
          </nav>
        </div>
        <div className="topbar-right">
          <span className={healthClass}>{backend}</span>
          <button
            type="button"
            className="round"
            aria-label={
              theme === "dark" ? "Switch to light mode" : "Switch to dark mode"
            }
            onClick={toggleTheme}
          >
            <Icon name={theme === "dark" ? "sun" : "moon"} size={18} />
          </button>
        </div>
      </header>
      <main>
        <Page hash={hash} />
      </main>
    </div>
  );
}
