import assert from 'node:assert/strict';
import { test } from 'node:test';
import HeliosNetwork from 'helios-network';
import { retainLargestConnectedComponent } from '../src/lib/connectedNetwork';

test('mantém o maior componente fraco, seus grupos, destinos e atributos para o Helios', async () => {
  const network = await HeliosNetwork.fromNodeLinkJSON({
    directed: true,
    nodes: ['isolated', 'a', 'b', 'another-isolated', 'c', 'd', 'e'].map(id => ({ id, label: id, ClusterName: id === 'e' ? 'B' : 'A' })),
    links: [{ source: 'a', target: 'b', weight: 2 }, { source: 'c', target: 'd', weight: 3 }, { source: 'e', target: 'a', weight: 1 }],
  });
  try {
    retainLargestConnectedComponent(network);
    assert.equal(network.nodeCount, 3);
    assert.equal(network.edgeCount, 2);
    assert.deepEqual(network.withBufferAccess(() => Array.from(network.nodeIndices), { nodeIndices: true }), [1, 2, 6]);
    assert.equal(network.getNodeStringAttribute('ClusterName', 6), 'B');
    assert.equal(network.getNodeStringAttribute('ClusterName', 1), 'A');
    assert.equal(network.getNodeStringAttribute('label', 2), 'b');
    assert.equal(network.getOutNeighbors(2).nodes.length, 0);
    assert.deepEqual(Array.from(network.getOutNeighbors(1).nodes), [2]);
    const restored = await HeliosNetwork.fromNodeLinkJSON(JSON.parse(await network.saveNodeLinkJSON({ format: 'string' })));
    try {
      assert.equal(restored.nodeCount, 3);
      assert.equal(restored.edgeCount, 2);
      assert.equal(restored.getNodeStringAttribute('label', 0), 'a');
    } finally { restored.dispose(); }
    retainLargestConnectedComponent(network);
    assert.equal(network.nodeCount, 3);
  } finally { network.dispose(); }
});

test('rede sem arestas informa que não há nós conectados', async () => {
  const network = await HeliosNetwork.fromNodeLinkJSON({ nodes: [{ id: 'a' }, { id: 'b' }], links: [] });
  try {
    assert.throws(() => retainLargestConnectedComponent(network), /não possui nós conectados/);
  } finally { network.dispose(); }
});

test('preserva arestas paralelas e laços de uma rede não direcionada', async () => {
  const network = await HeliosNetwork.fromNodeLinkJSON({
    directed: false,
    nodes: [{ id: 'a' }, { id: 'b' }, { id: 'c' }, { id: 'isolated' }],
    links: [{ source: 'a', target: 'b' }, { source: 'a', target: 'b' }, { source: 'b', target: 'c' }, { source: 'c', target: 'c' }],
  });
  try {
    retainLargestConnectedComponent(network);
    assert.equal(network.nodeCount, 3);
    assert.equal(network.edgeCount, 4);
  } finally { network.dispose(); }
});

test('empate mantém o primeiro componente e remove os demais', async () => {
  const network = await HeliosNetwork.fromNodeLinkJSON({
    nodes: ['a', 'b', 'c', 'd'].map(id => ({ id })),
    links: [{ source: 'a', target: 'b' }, { source: 'c', target: 'd' }],
  });
  try {
    retainLargestConnectedComponent(network);
    assert.deepEqual(network.withBufferAccess(() => Array.from(network.nodeIndices), { nodeIndices: true }), [0, 1]);
    assert.equal(network.edgeCount, 1);
  } finally { network.dispose(); }
});
