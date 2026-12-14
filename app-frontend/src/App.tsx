import { useCallback, useRef, useState } from "react";
import Research from "./components/Research";
import type { SearchCriteria } from "./types/network";
import Header from "./components/Header";
import NetworkPanel from "./components/NetworkPanel";
import NetworkSearch from "./components/NetworkSearch";
import type { NetworkSource, NetworkStats } from "./types/network";

export default function App() {
  const [status, setStatus] = useState<"empty" | "loading" | "ready" | "error">(
    "empty",
  );
  const [attempt, setAttempt] = useState(0);
  const [source, setSource] = useState<NetworkSource>({ kind: "demo" });
  const [stats, setStats] = useState<NetworkStats | null>(null);
  const [error, setError] = useState("");
  const [panel, open] = useState(false);
  const [draft, prepare] = useState<SearchCriteria | null>(null);
  const [original, remember] = useState<File | null>(null);

  const busy = useRef(false);

  function loadNetwork(nextSource: NetworkSource) {
    if (busy.current) return;
    busy.current = true;
    setSource(nextSource);
    setStats(null);
    setError("");
    setStatus("loading");
    setAttempt((value) => value + 1);
  }

  const finishLoading = useCallback((networkStats: NetworkStats) => {
    busy.current = false;
    setStats(networkStats);
    setStatus("ready");
  }, []);

  const failLoading = useCallback((message: string) => {
    busy.current = false;
    setError(message);
    setStatus("error");
  }, []);

  return (
    <div className="app-shell">
      <div className="space-background" aria-hidden="true" />
      <Header />
      <main
        id="main-content"
        className={`home-content${status !== "empty" ? " has-network" : ""}`}
        aria-label="Vertex"
      >
        <NetworkSearch
          busy={status === "loading"}
          onGenerate={(criteria, name) => {
            if (criteria.cited_author_id || criteria.cited_author_ids?.length) {
              loadNetwork({ kind: "search", criteria, name });
            } else {
              prepare(criteria);
              open(true);
            }
          }}
        />
        <NetworkPanel
          key={attempt}
          status={status}
          source={source}
          stats={stats}
          error={error}
          onReady={finishLoading}
          onError={failLoading}
          onRetry={() => loadNetwork(source)}
          onImport={(file) => {
            remember(file);
            loadNetwork({ kind: "file", file, mode: "giant" });
          }}
          onCluster={(network, markovTime) =>
            loadNetwork({ kind: "cluster", network, markovTime, name: "Rede clusterizada" })
          }
          onCancel={() => {
            busy.current = false;
            setStatus("empty");
            setStats(null);
            setError("");
          }}
        />
      </main>
      <button
        className="vh-open"
        disabled={status === "loading"}
        onClick={() => { prepare(null); open(true); }}
      >
        Coletas e análises
      </button>
      {panel && (
        <Research
          draft={draft}
          original={original}
          analyzed={(file) => {
            open(false);
            loadNetwork({ kind: "file", file, mode: "all" });
          }}
          close={() => open(false)}
          view={(file,collection) => {
            open(false);
            remember(file);
            loadNetwork({ kind: "file", file, mode: "all",collection });
          }}
        />
      )}
    </div>
  );
}
