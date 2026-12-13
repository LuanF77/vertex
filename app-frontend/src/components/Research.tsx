import { useState, useEffect } from "react";
import type { SearchCriteria } from "../types/network";
import { downloadBlob, exportNetworkJSON } from "../lib/networkExport";
import "./research.css";

const defaults = {
  component: "giant",
  tfidf_threshold:0.2,specter_threshold:0.7,neighbors:10,block:128,
  text: "both",
  storage: "auto",
  flow: "undirected",
  markov: 1,
  trials: 100,
  seed: 123,
  keywords: 10,
  ngrams: 3,
  clean: true,
  stop: true,
  lemma: true,
  ignore: "",
};
type Job = {
  signature?: string;
  id: string;
  search: SearchCriteria;
  created: string;
  settings: typeof defaults;
  total: number;
  collected: number;
  stage: string;
  status: string;
  error: string;
  n: number;
  coverage: number;
  clusters: number;
  mode: string;
  processed: number;
  subset?: string;
  pages: number;
  isolates: number;
  edges: number;
  usage?: { requests: number };
};
type Group = { index: number; size: number; name: string };
type Paper = {
  title: string;
  abstract: string;
  doi: string;
  id: string;
  publication_year: number;
  cited_by_count: number;
};
function session() {
  let id = localStorage.getItem("vh.session");
  if (!id) {
    id = Array.from(crypto.getRandomValues(new Uint8Array(32)), (x) =>
      x.toString(16).padStart(2, "0"),
    ).join("");
    localStorage.setItem("vh.session", id);
  }
  return id;
}
const title = (s: SearchCriteria) =>
  [s.network_type==="similarity"?(s.similarity_method==="specter"?"SPECTER":"TF-IDF"):"Citações",s.query,s.author_ids,s.institution_ids,s.country_codes,s.address,(s.year_from||s.year_to)?(s.year_from??"…")+"–"+(s.year_to??"…"):""].flat().filter(Boolean).join(" · ");

const working = (j: Job) => ["running", "queued"].includes(j.status);
export default function Research({
  draft,
  original,
  analyzed,
  close,
  view,

}: {
  draft: SearchCriteria | null;
  original: File | null;
  analyzed: (f: File) => void;
  close: () => void;
  view: (f: File,collection:string) => void;

}) {
  const [revision, revise] = useState(0);
  const [jobs, setJobs] = useState<Job[]>([]),
    [id, pick] = useState(""),
    [settings, set] = useState({...defaults,markov:draft?.markov_time??1});
  const [keys, setKeys] = useState([""]),
    [keyIndex, index] = useState(0),
    [balance, budget] = useState(""),
    [err, error] = useState(""),
    [pending, wait] = useState(false);
  const [groups, group] = useState<Group[]>([]),
    [c, select] = useState<number | null>(null),
    [papers, show] = useState<Paper[]>([]),
    [offset, page] = useState(0),
    [filter, find] = useState("");
  const job = jobs.find((j) => j.id === id),
    base = "/collections/" + id;
  const criteria=job?.search??draft;
  const similar=criteria?.network_type==="similarity";
  const semantic=criteria?.similarity_method==="specter";
  const personal = Boolean(keys[keyIndex]?.trim());
  const configuring = !id && !jobs.some(working) && Boolean(draft || original);
  async function request(
    path: string,
    body?: object,
    method = body ? "POST" : "GET",
    key = keys[keyIndex],
  ) {
    const headers: Record<string, string> = {
      "X-Vertex-Session": session(),
      "Content-Type": "application/json",
    };
    if (
      key &&
      (path.includes("usage") ||
        path.includes("estimate") ||
        path.endsWith("/run") ||
        path.includes("/run?") ||
        (path === "/collections" && method === "POST"))
    )
      headers["X-OpenAlex-Key"] = key.trim();
    const r = await fetch("/api" + path, {
      method,
      headers,
      body: body ? JSON.stringify(body) : undefined,
      cache: "no-store",
    });
    if (!r.ok) {
      const d = await r.json().catch(() => ({}));
      throw Error(
        typeof d.detail === "string"
          ? d.detail
          : "Confira os parâmetros da análise e a conexão com o servidor.",
      );
    }
    return r;
  }
  async function action(fn: () => Promise<void>) {
    error("");
    wait(true);
    try {
      await fn();
    } catch (e) {
      error(String(e));
    } finally {
      wait(false);
    }
  }
  async function refresh() {
    const list: Job[] = await (await request("/collections")).json();
    setJobs(list);
    return list;
  }
  useEffect(() => {
    const tick = () => refresh().catch((e) => error(String(e)));
    void tick();
    const t = setInterval(tick, 2500);
    return () => clearInterval(t);
  }, []);
  useEffect(() => {
    if (job?.status !== "ready") return;
    let valid = true;
    request(base + "/data")
      .then((r) => r.json())
      .then((data) => {
        if (valid) group(data);
      })
      .catch((e) => error(String(e)));
    return () => {
      valid = false;
    };
  }, [id, job?.status, job?.settings.keywords, job?.signature, revision]);
  function choose(j?: Job) {
    pick(j?.id || "");
    budget("");
    set(j?.settings || {...defaults,markov:draft?.markov_time??1});
    if (j?.id !== id) group([]);
    select(null);
    show([]);
    find("");
    page(0);
    error("");
  }
  async function start(path: string, body: object) {
    const j = await (await request(path, body)).json();
    setJobs(old => [j, ...old.filter(x => x.id !== j.id)]);
    choose(j);
    await refresh();
    revise((x) => x + 1);
  }
  async function list(i: number, pos = 0) {
    const data = await (
      await request(base + "/data?c=" + i + "&offset=" + pos)
    ).json();
    select(i);
    page(pos);
    show(data);
  }
  async function file(ext: string, subset = false, highlight = false) {
    const r = await request(
      base + "/export/" + ext + (subset ? "?c=" + c : ""),
    );
    if (ext === "view") {
      let data: BlobPart = await r.blob();
      if (highlight) {
        const g = JSON.parse(await (data as Blob).text());
        for (const n of g.nodes)
          if (n.ClusterIndex !== c) n.ClusterName = "Outras comunidades";
        data = JSON.stringify(g);
      }
      view(
        new File([data], (job?.search.query || "Vertex") + ".json", {
          type: "application/json",
        }), id,
      );
    } else
      downloadBlob(
        await r.blob(),
        "vertex-" + id.slice(0, 8) + (subset ? "-" + c : "") + "." + ext,
      );
  }
  const button = (name: string, fn: () => Promise<void>) => (
    <button key={name} disabled={pending} onClick={() => void action(fn)}>
      {name}
    </button>
  );
  const menu = (
    k: "flow" | "text",
    label: string,
    opts: Record<string, string>,
  ) => (
    <label>
      {label}
      <select
        value={settings[k]}
        onChange={(e) => set({ ...settings, [k]: e.target.value })}
      >
        {Object.entries(opts).map(([v, t]) => (
          <option key={v} value={v}>
            {t}
          </option>
        ))}
      </select>
    </label>
  );
  const num = (
    k: "markov" | "seed" | "keywords" | "tfidf_threshold" | "specter_threshold" | "neighbors" | "block",
    label: string,
    max: number,
  ) => (
    <label>
      {label}
      <input
        type="number"
        min={k.endsWith("threshold")?0.000001:k==="markov"?0.01:1}
        max={max}
        step={k.endsWith("threshold")||k==="markov"?"any":1}
        value={settings[k]}
        onChange={(e) => set({ ...settings, [k]: Number(e.target.value) })}
      />
    </label>
  );
  return (
    <div className="vh-overlay">
      <section
        className="vh"
        role="dialog"
        aria-modal="true"
        aria-label="Coletas e análises"
      >
        <header>
          <strong>Vertex / Coletas e análises</strong>
          <button onClick={close}>Fechar ×</button>
        </header>
        <div className="vh-body">
          <aside>
            <button className={!job ? "chosen" : ""} disabled={pending || jobs.some(working)} onClick={() => choose()}>
              Pesquisa atual
            </button>
            <h3>Histórico local</h3>
            {!jobs.length && <p>As coletas persistentes aparecerão aqui.</p>}
            {jobs.map((j) => (
              <button
                key={j.id}
                className={id === j.id ? "chosen" : ""}
                onClick={() => choose(j)}
              >
                {j.subset ? "Sub-rede · " : ""}
                {title(j.search)}
                <small>
                  {new Date(j.created).toLocaleString("pt-BR")} · {j.stage} ·{" "}
                  {j.collected}/{j.total} · t = {j.settings.markov} ·{" "}
                  {j.clusters ?? "…"} grupos
                </small>
              </button>
            ))}
          </aside>
          <article>
            {!id && jobs.some(working) && <p>Selecione a coleta em andamento no histórico para acompanhar o progresso.</p>}
            {err && <p role="alert">{err}</p>}
            <h2>
              {job
                ? title(job.search)
                : draft
                  ? title(draft)
                  : "Configurações e histórico"}
            </h2>
            {job && (
              <>
                <p>
                  {job.stage} · {job.collected} de {job.total} trabalhos ·{" "}
                  {job.pages} {job.pages===1?"página":"páginas"}
                  {job.usage?.requests != null &&
                    " · " +
                      job.usage.requests +
                      " requisições na sessão"}
                </p>
                <progress
                  max={job.stage === "Tokenização" ? job.n : job.total || 1}
                  value={
                    job.stage === "Tokenização" ? job.processed : job.collected
                  }
                />
                {job.error && <p role="alert">{job.error}</p>}
                {working(job)
                  ? button("Pausar", async () => {
                      await request(base + "/pause", {});
                      await refresh();
                    })
                  : button("Excluir coleta", async () => {
                      if (confirm("Excluir esta coleta e os arquivos dela?")) {
                        await request(base, undefined, "DELETE");
                        choose();
                        await refresh();
                      }
                    })}
                {job.status === "ready" && (
                  <p>
                    {job.n} nós analisados · {job.clusters} {job.clusters===1?"comunidade":"comunidades"} ·{" "}
                    {job.coverage} resumos (
                    {((100 * job.coverage) / job.n).toFixed(1)}%) ·{" "}
                    {job.mode.toUpperCase()}
                    <br />
                    Corpus original com {job.edges} {similar?"pares de similaridade":"citações internas"} e{" "}
                    {job.isolates} isolados.
                  </p>
                )}
              </>
            )}
            {configuring && draft && <details>
              <summary>{personal ? "Conta OpenAlex e saldo" : "Conta OpenAlex (opcional)"}</summary>
              <fieldset disabled={pending} className="vh-accounts">
              <p>
                Em branco usa a chave do servidor. Chaves temporárias são
                descartadas ao fechar o painel. Use HTTPS ou localhost.
              </p>
              {keys.map((k, i) => (
                <label key={i}>
                  <span>
                    <input
                      type="radio"
                      checked={keyIndex === i}
                      onChange={() => { index(i); budget(""); }}
                    />{" "}
                    Conta {i + 1}
                  </span>
                  <input
                    type="password"
                    autoComplete="off"
                    placeholder="Chave do servidor"
                    value={k}
                    onChange={(e) => {
                      index(i);
                      budget("");
                      setKeys(keys.map((x, j) => j === i ? e.target.value : x));
                    }}
                  />
                </label>
              ))}
              <button onClick={() => setKeys([...keys, ""])}>
                Adicionar conta
              </button>
              {keys.some(k => k.trim()) && button("Consultar saldos", async () => {
                const info = [];
                for (const [i, k] of keys.entries()) {
                  if (!k.trim()) continue;
                  try {
                    const b = await (
                      await request("/openalex/usage", undefined, "GET", k)
                    ).json();
                    info.push(
                      "Conta " +
                        (i + 1) +
                        " • US$ " +
                        b.daily_remaining_usd +
                        " disponíveis de " +
                        b.daily_budget_usd +
                        " • usados " +
                        b.daily_used_usd,
                    );
                  } catch {
                    info.push("Conta " + (i + 1) + " indisponível");
                  }
                }
                budget(info.join("\n"));
              })}
                {draft && personal && button("Estimar custo (1 consulta)", async () => {
                  const x = await (
                    await request("/collections/estimate", draft)
                  ).json();
                  budget(
                    x.total +
                      " trabalhos • " +
                      x.pages +
                      " páginas • ≈ US$ " +
                      x.usd +
                      " sem repetições ou prévia",
                  );
                })}
              {balance && <p role="status" style={{whiteSpace:"pre-line"}}>{balance}</p>}
              </fieldset>
            </details>}
            {configuring && <details open>
              <summary>Configurações avançadas</summary>
              <div className="vh-grid">

                {menu("text", "Palavras-chave", {
                  both: "Títulos e resumos",
                  title: "Títulos",
                  abstract: "Resumos",
                })}

                {similar ? <>
                  {num(semantic?"specter_threshold":"tfidf_threshold","Cosseno mínimo",1)}
                  {num("neighbors","Vizinhos por artigo",100)}
                  {num("block","Linhas por bloco (máx.)",2048)}
                  <small>Similaridade ponderada, sem direção. Só trabalhos com resumo formam conexões.</small>
                </> : menu("flow", "Fluxo do Infomap", {
                  undirected: "Não direcionado",
                  directed: "Direcionado",
                })}
                {num("markov", "Tempo de Markov", 100)}

                {num("seed", "Semente", 4294967295)}
                {num("keywords", "Palavras por grupo", 100)}

              </div>
              <label>
                Excluir termos adicionais, separados por vírgula
                <input
                  value={settings.ignore}
                  onChange={(e) => set({ ...settings, ignore: e.target.value })}
                />
              </label>
              {!draft && original && <p>Arquivo atual · {original.name}</p>}
              {!draft && original &&
                button("Analisar arquivo no servidor", async () => {
                  const { importNetworkFile } =
                    await import("../lib/importNetwork");
                  const net = await importNetworkFile(original);
                  try {
                    const network = JSON.parse(
                      await (await exportNetworkJSON(net)).text(),
                    );
                    const r = await request("/research/import", {
                      network,
                      settings,
                    });
                    analyzed(
                      new File([await r.blob()], "Análise.json", {
                        type: "application/json",
                      }),
                    );
                  } finally {
                    net.dispose();
                  }
                })}
            </details>}
            {configuring && draft && (
              <button className="vh-primary" disabled={pending} onClick={() => void action(() =>
                start("/collections", { search: {...draft,markov_time:settings.markov}, settings })
              )}>Iniciar nova coleta</button>
            )}
            {!id && !draft && <p>Use a busca da página principal para iniciar uma coleta.</p>}
            {job && !working(job) && job.status !== "ready" && <>
              <label>Chave pessoal para retomada (opcional)
                <input type="password" autoComplete="off" value={keys[keyIndex]}
                  placeholder="Em branco usa a conta do servidor"
                  onChange={e => setKeys(keys.map((x,i) => i === keyIndex ? e.target.value : x))} />
              </label>
              {button("Retomar coleta", () => start(base + "/run", settings))}
            </>}
            {job?.status === "ready" && (
              <>
                <button className="vh-primary" disabled={pending}
                  onClick={() => void action(() => file("view"))}>
                  Visualizar rede no HeliosWeb
                </button>
                <h3>Exportar rede</h3>
                {["json", "xnet", "csv", "xlsx", "txt", "sqlite", "jsonl"].map(
                  (k) => button(k.toUpperCase(), () => file(k)),
                )}
                <p>
                  JSONL contém a coleta original. SQLite inclui o corpus e as
                  frequências. PNG fica na visualização.
                </p>
                <h3>Comunidades</h3>
                <input
                  placeholder="Filtrar comunidades"
                  value={filter}
                  onChange={(e) => find(e.target.value)}
                />
                <div className="vh-list">
                  {groups
                    .filter((g) =>
                      g.name.toLowerCase().includes(filter.toLowerCase()),
                    )
                    .map((g) => (
                      <button
                        key={g.index}
                        className={c === g.index ? "chosen" : ""}
                        onClick={() => void action(() => list(g.index))}
                      >
                        <b>{g.size}</b> · {g.name}
                      </button>
                    ))}
                </div>
                {c !== null && (
                  <>
                    <h3>{groups[c]?.name}</h3>
                    {button("Destacar no Helios", () =>
                      file("view", false, true),
                    )}
                    {button("Visualizar sub-rede", () => file("view", true))}
                    {button("Reclusterizar como nova coleta", () =>
                      start(base + "/run?cluster=" + c, settings),
                    )}
                    {["txt", "csv", "json", "xnet", "xlsx"].map((k) =>
                      button("Grupo " + k.toUpperCase(), () => file(k, true)),
                    )}
                    <p>
                      Por citações · {offset + 1} a {offset + papers.length}
                    </p>
                    {offset > 0 &&
                      button("Anterior", () => list(c, offset - 50))}
                    {offset + 50 < groups[c]?.size &&
                      button("Próxima", () => list(c, offset + 50))}
                    {papers.map((p) => (
                      <details key={p.id}>
                        <summary>
                          {p.title || p.id} · {p.publication_year} ·{" "}
                          {p.cited_by_count} citações
                        </summary>
                        <p>{p.abstract || "Sem resumo"}</p>
                        <a
                          href={
                            p.doi?.startsWith("https://doi.org/") ? p.doi : p.id
                          }
                          target="_blank"
                          rel="noreferrer"
                        >
                          Abrir trabalho
                        </a>
                      </details>
                    ))}
                  </>
                )}
              </>
            )}
          </article>
        </div>
      </section>
    </div>
  );
}
