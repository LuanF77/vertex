import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { test } from 'node:test';
import HeliosNetwork, { AttributeType } from 'helios-network';
import { importNetworkFile } from '../src/lib/importNetwork';
import { exportFilename, exportNetworkJSON } from '../src/lib/networkExport';
import { getNodeColorMapping } from '../src/lib/nodeAttributes';

for (const extension of ['json', 'xnet', 'bxnet']) {
  test(`JSON exportado de ${extension.toUpperCase()} pode ser reimportado com atributos e topologia`, async () => {
    const bytes = await readFile(new URL(`./fixtures/rede-exemplo.${extension}`, import.meta.url));
    const source = await importNetworkFile({ name: `rede.${extension}`, arrayBuffer: async () => Uint8Array.from(bytes).buffer });
    try {
      const blob = await exportNetworkJSON(source);
      assert.equal(blob.type, 'application/json');
      const restored = await importNetworkFile({ name: 'exportada.json', arrayBuffer: () => blob.arrayBuffer() });
      try {
        assert.equal(restored.nodeCount, 3);
        assert.equal(restored.edgeCount, 2);
        assert.ok(restored.getOutNeighbors(0).nodes.includes(1));
        assert.ok(restored.getOutNeighbors(1).nodes.includes(2));
        assert.equal(restored.getNodeStringAttribute('label', 0), 'Alfa');
        const groups = getNodeColorMapping(restored, 'group', ['#ff0000', '#0000ff']);
        assert.deepEqual(groups.groups.map(({ label, count }) => ({ label, count })), [
          { label: 'Equipe A', count: 2 }, { label: 'Equipe B', count: 1 },
        ]);
        restored.withBufferAccess(() => {
          assert.deepEqual(Array.from(restored.getNodeAttributeBuffer('score').view).slice(0, 3), [1.5, 2.5, 3.5]);
        });
      } finally {
        restored.dispose();
      }
    } finally {
      source.dispose();
    }
  });
}

test('exportação preserva direção, nós isolados, arestas paralelas e atributos de aresta', async () => {
  const source = await HeliosNetwork.fromNodeLinkJSON({
    directed: true,
    multigraph: true,
    nodes: [{ id: 'a' }, { id: 'b' }, { id: 'isolated' }],
    links: [{ source: 'a', target: 'b', cost: 2.5 }, { source: 'a', target: 'b', cost: 7.5 }],
  });
  try {
    const blob = await exportNetworkJSON(source);
    assert.equal(JSON.parse(await blob.text()).directed, true);
    const restored = await importNetworkFile({ name: 'rede.json', arrayBuffer: () => blob.arrayBuffer() });
    try {
      assert.equal(restored.nodeCount, 3);
      assert.equal(restored.edgeCount, 2);
      assert.deepEqual(Array.from(restored.getOutNeighbors(0).nodes), [1, 1]);
      assert.equal(restored.getOutNeighbors(1).nodes.length, 0);
      assert.equal(restored.getOutNeighbors(2).nodes.length, 0);
      restored.withBufferAccess(() => {
        assert.deepEqual(Array.from(restored.getEdgeAttributeBuffer('cost').view).slice(0, 2), [2.5, 7.5]);
      });
    } finally {
      restored.dispose();
    }
  } finally {
    source.dispose();
  }
});

test('nomes de download usam o arquivo original sem extensão duplicada e sem caracteres de caminho', () => {
  assert.equal(exportFilename('Minha rede.BXNET', 'json'), 'Minha rede.json');
  assert.equal(exportFilename('rede.com.pontos.json', 'png'), 'rede.com.pontos.png');
  assert.equal(exportFilename('a/b\\c:xnet.json', 'json'), 'a-b-c-xnet.json');
  assert.equal(exportFilename(undefined, 'png'), 'vertex-helios.png');
  assert.equal(exportFilename('.json', 'json'), 'vertex-rede.json');
});

test('JSON omite buffers internos do renderizador que perderiam seus tipos nativos na reimportação', async () => {
  const source = await HeliosNetwork.fromNodeLinkJSON({ nodes: [{ id: 'a', group: 'Equipe A' }], links: [] });
  try {
    source.defineNodeAttribute('_helios_visuals_position', AttributeType.Float, 3);
    source.defineNodeAttribute('_helios_visuals_color', AttributeType.Float, 4);
    const blob = await exportNetworkJSON(source);
    const json = JSON.parse(await blob.text());
    assert.equal(json.nodes[0].group, 'Equipe A');
    assert.equal('_helios_visuals_position' in json.nodes[0], false);
    assert.equal('_helios_visuals_color' in json.nodes[0], false);
    assert.ok(source.getNodeAttributeInfo('_helios_visuals_position'));
    const restored = await importNetworkFile({ name: 'rede.json', arrayBuffer: () => blob.arrayBuffer() });
    try {
      assert.equal(restored.getNodeAttributeInfo('_helios_visuals_position'), null);
      assert.equal(restored.getNodeStringAttribute('group', 0), 'Equipe A');
    } finally {
      restored.dispose();
    }
  } finally {
    source.dispose();
  }
});


test('exportação preserva IDs OpenAlex e arestas para reimportação', async () => {
  const source = await HeliosNetwork.fromNodeLinkJSON({ nodes: [{id:'https://openalex.org/W1'}, {id:'https://openalex.org/W2'}], links: [{source:'https://openalex.org/W1', target:'https://openalex.org/W2'}] });
  try {
    const json = JSON.parse(await (await exportNetworkJSON(source)).text());
    assert.equal(json.nodes[0].id, 'https://openalex.org/W1');
    assert.equal(json.links[0].source, 'https://openalex.org/W1');
    const restored = await HeliosNetwork.fromNodeLinkJSON(json);
    try { assert.equal(restored.getNodeStringAttribute('_original_ids_', 0), 'https://openalex.org/W1'); }
    finally { restored.dispose(); }
  } finally { source.dispose(); }
});
