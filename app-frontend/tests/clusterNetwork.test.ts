import assert from 'node:assert/strict';
import { test } from 'node:test';
import { clusterNetwork } from '../src/lib/clusterNetwork';
import { getNodeColorMapping } from '../src/lib/nodeAttributes';

const result = {
  directed: false,
  nodes: [
    { id: 'a', title: 'Quantum particles', ClusterIndex: 0, ClusterName: 'A - quantum' },
    { id: 'b', title: 'Quantum networks', ClusterIndex: 0, ClusterName: 'A - quantum' },
    { id: 'c', title: 'Cancer therapy', ClusterIndex: 1, ClusterName: 'B - cancer' },
  ],
  links: [{ source: 'a', target: 'b', weight: 2.5 }],
};

test('envia JSON à API e lê a resposta diretamente no Helios, com os grupos', async (context) => {
  const controller = new AbortController();
  context.mock.method(globalThis, 'fetch', async (url: string, options: RequestInit) => {
    assert.equal(url, '/api/networks/cluster');
    assert.equal(options.method, 'POST');
    assert.equal(options.signal, controller.signal);
    assert.deepEqual(JSON.parse(options.body as string), { network: result, markov_time: 2 });
    return Response.json(result);
  });
  const network = await clusterNetwork(result, controller.signal, 2);
  try {
    assert.equal(network.nodeCount, 3);
    assert.equal(network.edgeCount, 1);
    const mapping = getNodeColorMapping(network, 'ClusterName', ['#ff0000', '#0000ff']);
    assert.deepEqual(mapping.groups.map(({ label, count }) => ({ label, count })), [
      { label: 'A - quantum', count: 2 }, { label: 'B - cancer', count: 1 },
    ]);
  } finally {
    network.dispose();
  }
});

test('mostra erros da API e rejeita respostas incompatíveis', async (context) => {
  const fetch = context.mock.method(globalThis, 'fetch', async () => Response.json({ detail: 'Recursos NLTK ausentes' }, { status: 503 }));
  await assert.rejects(clusterNetwork(result), /Recursos NLTK ausentes/);
  fetch.mock.mockImplementation(async () => Response.json({ detail: [{ msg: 'invalid' }] }, { status: 422 }));
  await assert.rejects(clusterNetwork(result), /Verifique a consulta ou os nós e as arestas/);
  fetch.mock.mockImplementation(async () => new Response('<html>erro</html>', { status: 502 }));
  await assert.rejects(clusterNetwork(result), /API não conseguiu/);
  fetch.mock.mockImplementation(async () => Response.json({ nodes: [], links: [] }));
  await assert.rejects(clusterNetwork(result), /inválida ou vazia/);
});

test('informa indisponibilidade da conexão e preserva o cancelamento', async (context) => {
  context.mock.method(globalThis, 'fetch', async () => { throw new TypeError('Failed to fetch'); });
  await assert.rejects(clusterNetwork(result), /API está em execução/);
  const controller = new AbortController();
  controller.abort();
  await assert.rejects(clusterNetwork(result, controller.signal), /Failed to fetch/);
});


test('preserva os pesos ao reclusterizar uma rede de similaridade', async (context) => {
  const similarity = { ...result, graph: { relation: 'similarity' } };
  context.mock.method(globalThis, 'fetch', async (_url: string, options: RequestInit) => {
    assert.deepEqual(JSON.parse(options.body as string), { network: similarity, markov_time: 0.5, weights: 'weight' });
    return Response.json(result);
  });
  const network = await clusterNetwork(similarity, undefined, 0.5);
  network.dispose();
});
