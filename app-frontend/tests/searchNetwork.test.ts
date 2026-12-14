import assert from 'node:assert/strict';
import { test } from 'node:test';
import { searchNetwork } from '../src/lib/searchNetwork';
import { getNodeColorMapping } from '../src/lib/nodeAttributes';
import type { SearchProgress } from '../src/types/network';

const result = {
  directed: true,
  graph: { source: 'OpenAlex', total_results: 3, collected_papers: 3, plotted_papers: 2, collection_complete: true, isolated_papers: 1, disconnected_papers: 0, cluster_count: 1 },
  nodes: [
    { id: 'https://openalex.org/W1', title: 'Redes neurais \u03b1', ClusterName: 'A - graph', ClusterIndex: 0 },
    { id: 'https://openalex.org/W2', title: 'Graph networks', ClusterName: 'A - graph', ClusterIndex: 0 },
  ],
  links: [{ source: 'https://openalex.org/W1', target: 'https://openalex.org/W2' }],
};

function streamed(events: object[], chunkSize = 64) {
  const bytes = new TextEncoder().encode(events.map(event => JSON.stringify(event)).join('\n') + '\n');
  const stream = new ReadableStream<Uint8Array>({
    start(controller) {
      for (let i = 0; i < bytes.length; i += chunkSize) controller.enqueue(bytes.slice(i, i + chunkSize));
      controller.close();
    },
  });
  return new Response(stream, { headers: { 'Content-Type': 'application/x-ndjson' } });
}

const collecting = { type: 'progress', stage: 'collecting', completed: 1, total: 3 };

test('envia somente a consulta e recebe progresso fragmentado e UTF-8 antes da rede completa', async (context) => {
  const query = '(cancer OR tumor) AND "machine learning"';
  const progress: SearchProgress[] = [];
  context.mock.method(globalThis, 'fetch', async (url: string, options: RequestInit) => {
    assert.equal(url, '/api/networks/search');
    assert.deepEqual(JSON.parse(options.body as string), { query });
    assert.equal((options.headers as Record<string, string>).Accept, 'application/x-ndjson');
    return streamed([collecting, { ...collecting, completed: 3 }, { type: 'progress', stage: 'clustering', completed: null, total: null }, { type: 'network', network: result }], 1);
  });
  const { network, summary } = await searchNetwork({ query }, value => progress.push(value));
  try {
    assert.equal(network.nodeCount, 2);
    assert.equal(network.edgeCount, 1);
    assert.equal(network.getNodeStringAttribute('title', 0), 'Redes neurais \u03b1');
    assert.equal(network.getOutNeighbors(0).nodes[0], 1);
    assert.equal(network.getOutNeighbors(1).nodes.length, 0);
    assert.deepEqual(progress.map(value => value.completed), [1, 3, null]);
    assert.deepEqual(summary, { totalResults: 3, isolatedPapers: 1, disconnectedPapers: 0, clusterCount: 1 });
    assert.deepEqual(getNodeColorMapping(network, 'ClusterName', ['#ff0000', '#0000ff']).groups.map(group => group.count), [2]);
  } finally { network.dispose(); }
});

test('falha na coleta após páginas recebidas não apresenta uma rede parcial', async (context) => {
  context.mock.method(globalThis, 'fetch', async () => streamed([collecting, { type: 'error', status: 429, message: 'Limite do OpenAlex atingido' }]));
  const progress: SearchProgress[] = [];
  await assert.rejects(searchNetwork({ query: 'graph' }, value => progress.push(value)), /Limite do OpenAlex/);
  assert.equal(progress[0].completed, 1);
});

test('envia várias seleções por filtro mesmo com o tópico vazio', async (context) => {
  const criteria = {
    author_ids: ['A123', 'A456', 'A789'],
    institution_ids: ['I123', 'I456'],
    country_codes: ['BR', 'PT'],
    address: '"São Paulo" OR "Lisboa"',
  };
  const fetch = context.mock.method(globalThis, 'fetch', async (_url: string, options: RequestInit) => {
    assert.deepEqual(JSON.parse(options.body as string), criteria);
    return streamed([{ type: 'network', network: result }]);
  });
  const { network } = await searchNetwork(criteria, () => undefined);
  network.dispose();
  assert.equal(fetch.mock.callCount(), 1);
});

test('lê rede de cinco autores com tópico nulo em uma resposta antiga', async (context) => {
  const criteria = { author_ids: ['A1', 'A2', 'A3', 'A4', 'A5'] };
  const graph = {
    ...result.graph,
    query: null,
    search_scope: 'authorships',
    search_filters: criteria,
    openalex_usage: { requests: 1, pages: 1, credits: null, credits_complete: false },
  };
  context.mock.method(globalThis, 'fetch', async () => streamed([{ type: 'network', network: { ...result, graph } }]));

  const { network, summary } = await searchNetwork(criteria, () => undefined);
  try {
    assert.equal(network.nodeCount, 2);
    assert.equal(network.edgeCount, 1);
    assert.deepEqual(summary.usage, { requests: 1, pages: 1, credits: null, creditsComplete: false });
  } finally { network.dispose(); }
});

test('rejeita uma transmissão encerrada sem resultado, mesmo com coleta em 100%', async (context) => {
  context.mock.method(globalThis, 'fetch', async () => streamed([{ ...collecting, completed: 3 }]));
  await assert.rejects(searchNetwork({ query: 'graph' }, () => undefined), /antes de receber a rede completa/);
});

test('rejeita resultados incompletos ou sem declaração de coleta completa', async (context) => {
  const fetch = context.mock.method(globalThis, 'fetch', async () => streamed([{ type: 'network', network: { ...result, graph: { ...result.graph, total_results: 250 } } }]));
  await assert.rejects(searchNetwork({ query: 'graph' }, () => undefined), /informações incompletas/);
  fetch.mock.mockImplementation(async () => streamed([{ type: 'network', network: { ...result, graph: { ...result.graph, collection_complete: false } } }]));
  await assert.rejects(searchNetwork({ query: 'graph' }, () => undefined), /informações incompletas/);
});

test('confere a contabilidade dos isolados mesmo quando excedem o número de nós exibidos', async (context) => {
  const graph = { ...result.graph, total_results: 10, collected_papers: 10, isolated_papers: 8 };
  const fetch = context.mock.method(globalThis, 'fetch', async () => streamed([{ type: 'network', network: { ...result, graph } }]));
  const { network, summary } = await searchNetwork({ query: 'graph' }, () => undefined);
  try {
    assert.equal(network.nodeCount, 2);
    assert.equal(summary.totalResults, 10);
    assert.equal(summary.isolatedPapers, 8);
  } finally { network.dispose(); }
  for (const invalid of [{ plotted_papers: 3 }, { isolated_papers: 7 }, { collected_papers: 9 }, { isolated_papers: -1 }]) {
    fetch.mock.mockImplementation(async () => streamed([{ type: 'network', network: { ...result, graph: { ...graph, ...invalid } } }]));
    await assert.rejects(searchNetwork({ query: 'graph' }, () => undefined), /informações incompletas/);
  }
});

test('informa falta de chave antes do início do streaming', async (context) => {
  context.mock.method(globalThis, 'fetch', async () => Response.json({ detail: 'Configure OPENALEX_API_KEY no backend' }, { status: 503 }));
  await assert.rejects(searchNetwork({ query: 'graph' }, () => undefined), /OPENALEX_API_KEY/);
});

test('distingue isolados de artigos com arestas fora do maior componente', async (context) => {
  const graph = { ...result.graph, total_results: 7, collected_papers: 7, isolated_papers: 1, disconnected_papers: 4 };
  const fetch = context.mock.method(globalThis, 'fetch', async () => streamed([{ type: 'network', network: { ...result, graph } }]));
  const { network, summary } = await searchNetwork({ query: 'graph' }, () => undefined);
  try {
    assert.equal(network.nodeCount, 2);
    assert.deepEqual(summary, { totalResults: 7, isolatedPapers: 1, disconnectedPapers: 4, clusterCount: 1 });
  } finally { network.dispose(); }
  for (const disconnected_papers of [-1, 3, 4.5, undefined]) {
    fetch.mock.mockImplementation(async () => streamed([{ type: 'network', network: { ...result, graph: { ...graph, disconnected_papers } } }]));
    await assert.rejects(searchNetwork({ query: 'graph' }, () => undefined), /informações incompletas/);
  }
});

test('recusa contagens inválidas e erro recebido após um resultado', async (context) => {
  const fetch = context.mock.method(globalThis, 'fetch', async () => streamed([{ ...collecting, completed: -1 }]));
  await assert.rejects(searchNetwork({ query: 'graph' }, () => undefined), /Contagem de progresso inválida/);
  fetch.mock.mockImplementation(async () => streamed([{ type: 'network', network: result }, { type: 'error', message: 'Processamento interrompido' }]));
  await assert.rejects(searchNetwork({ query: 'graph' }, () => undefined), /Processamento interrompido/);
});

test('propaga o cancelamento durante a transmissão e libera o leitor', async (context) => {
  const controller = new AbortController();
  context.mock.method(globalThis, 'fetch', async (_url: string, options: RequestInit) => {
    assert.equal(options.signal, controller.signal);
    const stream = new ReadableStream<Uint8Array>({
      start(streamController) {
        streamController.enqueue(new TextEncoder().encode(JSON.stringify(collecting) + '\n'));
        controller.signal.addEventListener('abort', () => streamController.error(new DOMException('Aborted', 'AbortError')));
      },
    });
    return new Response(stream, { headers: { 'Content-Type': 'application/x-ndjson' } });
  });
  await assert.rejects(searchNetwork({ query: 'graph' }, () => controller.abort(), controller.signal), /Aborted/);
});

test('pausa mantém a contagem e o consumo até a retomada da mesma execução', async (context) => {
  const usage = { requests: 2, pages: 1, credits: 10, credits_complete: true };
  const finalUsage = { requests: 3, pages: 2, credits: 20, credits_complete: true };
  const progress: SearchProgress[] = [];
  const fetch = context.mock.method(globalThis, 'fetch', async () => streamed([
    { ...collecting, completed: 2, usage: { ...usage, requests: 1 } },
    { ...collecting, stage: 'waiting', completed: 2, usage, reason: 'new_account', retry_at: '2026-11-17T12:05:00Z', retry_after: 300 },
    { ...collecting, completed: 3, usage: finalUsage },
    { type: 'network', network: { ...result, graph: { ...result.graph, openalex_usage: finalUsage } } },
  ]));
  const { network, summary } = await searchNetwork({ query: 'graph' }, value => progress.push(value));
  try {
    assert.equal(fetch.mock.callCount(), 1);
    assert.deepEqual(progress.map(value => value.completed), [2, 2, 3]);
    assert.equal(progress[1].stage, 'waiting');
    assert.equal(progress[1].retryAfter, 300);
    assert.deepEqual(summary.usage, { requests: 3, pages: 2, credits: 20, creditsComplete: true });
  } finally { network.dispose(); }
});

test('erro de franquia preserva diagnóstico de consumo, sem transformar crédito em custo estimado', async (context) => {
  const progress: SearchProgress[] = [];
  context.mock.method(globalThis, 'fetch', async () => streamed([
    collecting,
    { type: 'error', kind: 'daily_budget', message: 'Franquia diária esgotada', usage: { requests: 2, pages: 1, credits: 10, credits_complete: false } },
  ]));
  await assert.rejects(searchNetwork({ query: 'graph' }, value => progress.push(value)), /Franquia diária esgotada/);
  assert.deepEqual(progress.at(-1)?.usage, { requests: 2, pages: 1, credits: 10, creditsComplete: false });
});

test('recusa intervalo de pausa inválido', async (context) => {
  context.mock.method(globalThis, 'fetch', async () => streamed([
    { ...collecting, stage: 'waiting', reason: 'rate_limit', retry_at: 'invalid', retry_after: -1 },
  ]));
  await assert.rejects(searchNetwork({ query: 'graph' }, () => undefined), /Intervalo de retomada inválido/);
});

test('acompanha as etapas dos trabalhos do pesquisador e dos artigos citantes', async (context) => {
  const progress: SearchProgress[] = [];
  context.mock.method(globalThis, 'fetch', async (_url: string, options: RequestInit) => {
    assert.deepEqual(JSON.parse(options.body as string), { cited_author_id: 'A123', network_type: 'citation' });
    return streamed([
      { type: 'progress', stage: 'collecting_author', completed: 2, total: 2 },
      { type: 'progress', stage: 'collecting_citers', completed: 3, total: null },
      { type: 'network', network: result },
    ]);
  });
  const { network } = await searchNetwork({ cited_author_id: 'A123', network_type: 'citation' }, value => progress.push(value));
  network.dispose();
  assert.deepEqual(progress.map(value => value.stage), ['collecting_author', 'collecting_citers']);
  assert.equal(progress[1].total, null);
});

test('envia múltiplos autores citados e acompanha as etapas de coleta', async (context) => {
  const criteria = { cited_author_ids: ['A123', 'A456'] };
  const progress: SearchProgress[] = [];
  context.mock.method(globalThis, 'fetch', async (_url: string, options: RequestInit) => {
    assert.deepEqual(JSON.parse(options.body as string), criteria);
    return streamed([
      { type: 'progress', stage: 'collecting_author', completed: 2, total: 2 },
      { type: 'progress', stage: 'collecting_citers', completed: 3, total: null },
      { type: 'network', network: result },
    ]);
  });
  const { network } = await searchNetwork(criteria, value => progress.push(value));
  network.dispose();
  assert.deepEqual(progress.map(value => value.stage), ['collecting_author', 'collecting_citers']);
});
