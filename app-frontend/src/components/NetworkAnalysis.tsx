import { useMemo, useState } from 'react';
import type { FilterRule } from 'helios-web';
import { downloadBlob } from '../lib/networkExport';
import { postRequest } from '../lib/requestNetwork';
import { doiUrl } from '../lib/articleDetails';

type Item = Record<string, unknown> & { id: string | number };
type Link = Record<string, unknown> & { source: string | number; target: string | number };
type Network = { nodes: Item[]; links: Link[]; graph?: Record<string, unknown> };
type Metrics = { id: string | number; degree: number; betweenness: number };
type Props = { getNetwork: () => Promise<Blob>; applyFilters: (rules: FilterRule[]) => void };

function csv(rows: Record<string, unknown>[], columns: string[]) {
  const cell = (value: unknown) => `"${String(value ?? '').replace(/^[=+@\-\t\r]/, "'$&").replace(/"/g, '""')}"`;
  return new Blob(['\ufeff', [columns.map(cell).join(','), ...rows.map((row) => columns.map((key) => cell(row[key])).join(','))].join('\r\n')], { type: 'text/csv;charset=utf-8' });
}

export default function NetworkAnalysis({ getNetwork, applyFilters }: Props) {
  const [network, setNetwork] = useState<Network | null>(null);
  const [error, setError] = useState('');
  const [working, setWorking] = useState(false);
  const [query, setQuery] = useState('');
  const [field, setField] = useState('title');
  const [cluster, setCluster] = useState('');
  const [yearFrom, setYearFrom] = useState('');
  const [yearTo, setYearTo] = useState('');
  const [minimum, setMinimum] = useState('');
  const [metrics, setMetrics] = useState<Metrics[]>([]);
  const [comparison, setComparison] = useState<{ time: number; groups: number; sizes: number[] }[]>([]);
  const [times, setTimes] = useState('0.5, 1, 2');
  const [selectedCluster, setSelectedCluster] = useState('');
  async function prepare() {
    setWorking(true); setError('');
    try {
      const snapshot = JSON.parse(await (await getNetwork()).text()) as Network;
      setNetwork(snapshot);
      const saved = typeof snapshot.graph?.vertex_settings === 'string' ? JSON.parse(snapshot.graph.vertex_settings) : null;
      if (saved && typeof saved === 'object') {
        if (typeof saved.query === 'string') setQuery(saved.query);
        if (['title','doi','authors','institutions'].includes(saved.field)) setField(saved.field);
        if (typeof saved.cluster === 'string') setCluster(saved.cluster);
        if (typeof saved.yearFrom === 'string') setYearFrom(saved.yearFrom);
        if (typeof saved.yearTo === 'string') setYearTo(saved.yearTo);
        if (typeof saved.minimum === 'string') setMinimum(saved.minimum);
        if (typeof saved.times === 'string') setTimes(saved.times);
      }
    }
    catch { setError('Não foi possível preparar a análise da rede.'); }
    finally { setWorking(false); }
  }
  const clusters = useMemo(() => [...new Set((network?.nodes ?? []).map((n) => String(n.ClusterName ?? '')).filter(Boolean))].sort(), [network]);
  const filtered = useMemo(() => (network?.nodes ?? []).filter((n) => {
    const year = Number(n.publication_year);
    return (!query || String(n[field] ?? '').toLocaleLowerCase().includes(query.toLocaleLowerCase()))
      && (!cluster || n.ClusterName === cluster)
      && (!yearFrom || (Number.isFinite(year) && year >= Number(yearFrom)))
      && (!yearTo || (Number.isFinite(year) && year <= Number(yearTo)))
      && (!minimum || Number(n.cited_by_count ?? -1) >= Number(minimum));
  }), [network, query, field, cluster, yearFrom, yearTo, minimum]);
  const years = useMemo(() => {
    const counts = new Map<number, number>();
    for (const node of filtered) { const year = Number(node.publication_year); if (year >= 1800 && year <= 2100) counts.set(year, (counts.get(year) ?? 0) + 1); }
    return [...counts].sort((a, b) => a[0] - b[0]);
  }, [filtered]);
  const visibleIds = useMemo(() => new Set(filtered.map((node) => String(node.id))), [filtered]);
  const activeLinks = (network?.links ?? []).filter((link) => visibleIds.has(String(link.source)) && visibleIds.has(String(link.target)));
  function apply() {
    if (filtered.length === 0) { setError('Nenhum artigo corresponde aos filtros; ajuste os critérios antes de aplicar à rede.'); return; }
    setError('');
    const rules: FilterRule[] = [];
    if (query) rules.push({ type: 'categorical', attribute: field, values: [...new Set(filtered.map((node) => String(node[field] ?? '')).filter(Boolean))] });
    if (cluster) rules.push({ type: 'categorical', attribute: 'ClusterName', values: [cluster] });
    if (yearFrom || yearTo) rules.push({ type: 'numeric', attribute: 'publication_year', min: Number(yearFrom || 1800), max: Number(yearTo || 2100) });
    if (minimum) rules.push({ type: 'numeric', attribute: 'cited_by_count', min: Number(minimum), max: Number.MAX_SAFE_INTEGER });
    applyFilters(rules);
  }
  async function calculate() {
    if (!network) return;
    setWorking(true); setError('');
    try {
      const response = await postRequest('/api/networks/analyze', { network });
      const data = await response.json() as { nodes: Metrics[] };
      setMetrics(data.nodes);
    } catch (e) { setError(e instanceof Error ? e.message : 'Falha na análise.'); }
    finally { setWorking(false); }
  }
  async function compare() {
    if (!network) return;
    const values = times.split(/[,;\s]+/).filter(Boolean).map(Number);
    if (!values.length || values.length > 8 || values.some((v) => !Number.isFinite(v) || v < 0.01 || v > 100)) { setError('Informe de 1 a 8 valores entre 0,01 e 100, separados por vírgulas.'); return; }
    setWorking(true); setError(''); setComparison([]);
    try {
      const results = [];
      for (const time of values) {
        const response = await postRequest('/api/networks/cluster', { network, markov_time: time, ...(network.graph?.relation === 'similarity' ? { weights: 'weight' } : {}) });
        const result = await response.json() as Network;
        const counts = new Map<string, number>();
        for (const node of result.nodes) { const group = String(node.ClusterIndex); counts.set(group, (counts.get(group) ?? 0) + 1); }
        results.push({ time, groups: counts.size, sizes: [...counts.values()].sort((a, b) => b - a) });
      }
      setComparison(results);
    } catch (e) { setError(e instanceof Error ? e.message : 'Falha na comparação.'); }
    finally { setWorking(false); }
  }
  const top = [...metrics].sort((a, b) => b.betweenness - a.betweenness).slice(0, 10);
  return <details className="analysis-panel"><summary>Explorar e analisar a rede</summary>
    {!network ? <p><button type="button" onClick={() => void prepare()} disabled={working}>Preparar análise</button> Usa a rede exibida, sem consultar o OpenAlex.</p> : <>
      <p>Filtros afetam a visualização e a tabela; não recalculam os clusters. A análise e a comparação usam a rede completa exibida.</p>
      <div className="analysis-fields">
        <label>Buscar em <select value={field} onChange={(e) => setField(e.target.value)}><option value="title">Título</option><option value="doi">DOI</option><option value="authors">Autores</option><option value="institutions">Instituições</option></select></label>
        <label>Texto <input value={query} onChange={(e) => setQuery(e.target.value)} /></label>
        <label>Cluster <select value={cluster} onChange={(e) => setCluster(e.target.value)}><option value="">Todos</option>{clusters.map((c) => <option key={c}>{c}</option>)}</select></label>
        <label>De <input type="number" value={yearFrom} onChange={(e) => setYearFrom(e.target.value)} /></label>
        <label>Até <input type="number" value={yearTo} onChange={(e) => setYearTo(e.target.value)} /></label>
        <label>Citações mínimas <input type="number" min="0" value={minimum} onChange={(e) => setMinimum(e.target.value)} /></label>
        <button onClick={apply} type="button">Aplicar à rede</button>
        <button onClick={() => { setQuery(''); setCluster(''); setYearFrom(''); setYearTo(''); setMinimum(''); applyFilters([]); }} type="button">Limpar filtros</button>
      </div>
      <p>{filtered.length} de {network.nodes.length} artigos correspondem aos filtros.</p>
      <details><summary>Artigos encontrados</summary><ul>{filtered.slice(0, 100).map((n) => <li key={String(n.id)}>{String(n.title || n.label || n.id)} {n.publication_year ? `(${n.publication_year})` : ''} {doiUrl(String(n.doi ?? '')) && <a href={doiUrl(String(n.doi))!} target="_blank" rel="noreferrer">DOI</a>}</li>)}</ul>{filtered.length > 100 && <p>Exibindo os primeiros 100; exporte o CSV para a lista completa.</p>}</details>
      <details><summary>Explorar clusters</summary><label>Cluster <select value={selectedCluster} onChange={(e) => setSelectedCluster(e.target.value)}><option value="">Selecione</option>{clusters.map((c) => <option key={c}>{c}</option>)}</select></label>{selectedCluster && <><p>{selectedCluster} · {network.nodes.filter((n) => n.ClusterName === selectedCluster).length} artigos</p><ul>{network.nodes.filter((n) => n.ClusterName === selectedCluster).sort((a,b) => Number(b.cited_by_count ?? 0) - Number(a.cited_by_count ?? 0)).slice(0,20).map((n) => <li key={String(n.id)}>{String(n.title || n.label || n.id)} · {String(n.publication_year ?? 'ano indisponível')} · {String(n.cited_by_count ?? 0)} citações</li>)}</ul><button type="button" onClick={() => { setQuery(''); setYearFrom(''); setYearTo(''); setMinimum(''); setCluster(selectedCluster); applyFilters([{ type:'categorical', attribute:'ClusterName', values:[selectedCluster] }]); }}>Mostrar somente este cluster</button></>}</details>
      <details><summary>Publicações por ano</summary>{years.length ? <ul>{years.map(([year, count]) => <li key={year}><button type="button" onClick={() => { setYearFrom(String(year)); setYearTo(String(year)); }}>{year}</button> <span aria-hidden="true">{'▮'.repeat(Math.min(30, count))}</span> {count}</li>)}</ul> : <p>Não há anos disponíveis nos artigos filtrados.</p>}</details>
      <details><summary>Artigos mais citados e artigos-ponte</summary><button disabled={working} onClick={() => void calculate()} type="button">Calcular métricas</button><p>Intermediação por caminhos mínimos em grafo não direcionado e sem pesos; valores altos sugerem possíveis pontes. Limitado a 2.000 nós.</p><ol>{top.map((m) => { const n = network.nodes.find((node) => String(node.id) === String(m.id)); return <li key={String(m.id)}>{String(n?.title || n?.label || m.id)} · intermediação {m.betweenness.toFixed(1)} · grau {m.degree}</li>; })}</ol><p>Mais citados:</p><ol>{[...network.nodes].sort((a,b) => Number(b.cited_by_count ?? 0)-Number(a.cited_by_count ?? 0)).slice(0,10).map((n) => <li key={String(n.id)}>{String(n.title || n.label || n.id)} · {String(n.cited_by_count ?? 0)} citações</li>)}</ol></details>
      <details><summary>Comparar tempos de Markov</summary><label>Valores separados por vírgulas <input value={times} onChange={(e) => setTimes(e.target.value)} /></label><button disabled={working} onClick={() => void compare()} type="button">Comparar</button><table><thead><tr><th>Tempo</th><th>Clusters</th><th>Tamanhos (maiores primeiro)</th></tr></thead><tbody>{comparison.map((r, i) => <tr key={i}><td>{r.time}</td><td>{r.groups}</td><td>{r.sizes.join(', ')}</td></tr>)}</tbody></table></details>
      <p><button type="button" onClick={() => {
        const saved = { ...network, graph: { ...network.graph, vertex_settings: JSON.stringify({query, field, cluster, yearFrom, yearTo, minimum, times}) } };
        downloadBlob(new Blob([JSON.stringify(saved, null, 2)], {type:'application/json'}), 'vertex-analise.json');
      }}>Salvar análise (JSON)</button> <small>Importe este arquivo e abra a análise para recuperar os filtros; aplique-os à rede novamente.</small></p>
      <p><button type="button" onClick={() => downloadBlob(csv(filtered.map((node) => ({ ...node, degree: metrics.find((metric) => String(metric.id) === String(node.id))?.degree, betweenness: metrics.find((metric) => String(metric.id) === String(node.id))?.betweenness })), ['id','title','doi','publication_year','authors','institutions','cited_by_count','ClusterName','degree','betweenness']), 'vertex-artigos.csv')}>Exportar artigos CSV</button> <button type="button" onClick={() => downloadBlob(csv(activeLinks, ['source','target','weight']), 'vertex-conexoes.csv')}>Exportar conexões CSV</button></p>
    </>}{working && <p role="status">Processando…</p>}{error && <p role="alert">{error}</p>}</details>;
}
