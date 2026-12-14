import type { RequestUsage, SearchCriteria, SearchProgress, SearchSummary } from '../types/network';
import { postRequest, readNetworkData } from './requestNetwork';

function readUsage(value: unknown): RequestUsage | undefined {
  if (value === undefined) return undefined;
  if (!value || typeof value !== 'object' || !('requests' in value) || !('pages' in value)
    || !('credits' in value) || !('credits_complete' in value)
    || typeof value.requests !== 'number' || !Number.isSafeInteger(value.requests) || value.requests < 0
    || typeof value.pages !== 'number' || !Number.isSafeInteger(value.pages) || value.pages < 0 || value.pages > value.requests
    || (value.credits !== null && (typeof value.credits !== 'number' || !Number.isFinite(value.credits) || value.credits < 0))
    || typeof value.credits_complete !== 'boolean') throw new Error('Dados de consumo da API inválidos.');
  return { requests: value.requests, pages: value.pages, credits: value.credits, creditsComplete: value.credits_complete };
}

export async function searchNetwork(criteria: SearchCriteria, onProgress: (progress: SearchProgress) => void, signal?: AbortSignal) {
  const response = await postRequest('/api/networks/search', criteria, signal, 'application/x-ndjson');
  if (!response.body || !response.headers.get('content-type')?.includes('application/x-ndjson')) {
    throw new Error('A API não retornou o progresso da geração. Atualize o backend e tente novamente.');
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let fragments: string[] = [];
  let result: unknown;
  let latestProgress: SearchProgress = { stage: 'collecting', completed: 0, total: null };

  function readEvent(line: string) {
    if (!line.trim()) return;
    let event: unknown;
    try { event = JSON.parse(line); } catch { throw new Error('A transmissão da rede foi interrompida ou retornou dados inválidos.'); }
    if (!event || typeof event !== 'object' || !('type' in event)) throw new Error('Evento de geração inválido.');
    if (event.type === 'error') {
      if ('usage' in event) onProgress({ ...latestProgress, usage: readUsage(event.usage) });
      throw new Error('message' in event && typeof event.message === 'string' ? event.message : 'Não foi possível concluir a geração da rede.');
    }
    if (event.type === 'network' && 'network' in event && result === undefined) {
      result = event.network;
      return;
    }
    if (event.type !== 'progress' || !('stage' in event) || !('completed' in event) || !('total' in event)
      || !['collecting', 'collecting_author', 'collecting_citers', 'waiting', 'building', 'clustering', 'transferring'].includes(String(event.stage))) {
      throw new Error('Evento de geração inválido.');
    }
    const { completed, total } = event;
    if ((completed !== null && (typeof completed !== 'number' || !Number.isSafeInteger(completed) || completed < 0))
      || (total !== null && (typeof total !== 'number' || !Number.isSafeInteger(total) || total < 0))) {
      throw new Error('Contagem de progresso inválida.');
    }
    const progress: SearchProgress = { stage: event.stage as SearchProgress['stage'], completed, total };
    if ('usage' in event) progress.usage = readUsage(event.usage);
    if (event.stage === 'waiting') {
      if (!('retry_at' in event) || typeof event.retry_at !== 'string' || !Number.isFinite(Date.parse(event.retry_at))
        || !('retry_after' in event) || typeof event.retry_after !== 'number' || !Number.isSafeInteger(event.retry_after) || event.retry_after < 0
        || !('reason' in event) || !['new_account', 'rate_limit', 'temporary'].includes(String(event.reason))) {
        throw new Error('Intervalo de retomada inválido.');
      }
      progress.retryAt = event.retry_at;
      progress.retryAfter = event.retry_after;
      progress.waitReason = event.reason as SearchProgress['waitReason'];
    }
    latestProgress = progress;
    onProgress(progress);
  }

  function readChunk(text: string) {
    let start = 0;
    let newline: number;
    while ((newline = text.indexOf('\n', start)) !== -1) {
      fragments.push(text.slice(start, newline));
      readEvent(fragments.join(''));
      fragments = [];
      start = newline + 1;
    }
    if (start < text.length) fragments.push(text.slice(start));
  }

  try {
    while (true) {
      const { value, done } = await reader.read();
      readChunk(done ? decoder.decode() : decoder.decode(value, { stream: true }));
      if (done) break;
    }
    if (fragments.length) readEvent(fragments.join(''));
  } finally {
    await reader.cancel().catch(() => undefined);
    reader.releaseLock();
  }
  if (result === undefined) throw new Error('A geração terminou antes de receber a rede completa. Tente novamente.');
  const { network, metadata } = await readNetworkData(result);
  const { total_results, collected_papers, plotted_papers, isolated_papers, disconnected_papers, cluster_count } = metadata;
  if (metadata.collection_complete !== true
    || typeof total_results !== 'number' || !Number.isSafeInteger(total_results) || total_results < 1
    || collected_papers !== total_results || plotted_papers !== network.nodeCount
    || typeof isolated_papers !== 'number' || !Number.isSafeInteger(isolated_papers) || isolated_papers < 0
    || typeof disconnected_papers !== 'number' || !Number.isSafeInteger(disconnected_papers) || disconnected_papers < 0
    || plotted_papers + isolated_papers + disconnected_papers !== collected_papers
    || typeof cluster_count !== 'number' || !Number.isInteger(cluster_count) || cluster_count < 1 || cluster_count > network.nodeCount) {
    network.dispose();
    throw new Error('A API retornou informações incompletas sobre a pesquisa.');
  }
  const summary: SearchSummary = { totalResults: total_results, isolatedPapers: isolated_papers, disconnectedPapers: disconnected_papers, clusterCount: cluster_count };
  const usage = readUsage(metadata.openalex_usage);
  if (usage) summary.usage = usage;
  return { network, summary };
}
