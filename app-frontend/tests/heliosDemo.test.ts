import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createDemoNetwork } from '../src/lib/heliosDemo';
import { getNodeAttributes, getNodeColorMapping } from '../src/lib/nodeAttributes';
import { AttributeType } from 'helios-network';

const palette = Array.from({ length: 18 }, (_, index) => `#${(index + 1).toString(16).padStart(6, '0')}`);

test('reproduz a topologia do exemplo oficial Helios: 10k nós, 20k arestas e 120 atalhos', async () => {
  const network = await createDemoNetwork();
  try {
    assert.equal(network.nodeCount, 10_000);
    assert.equal(network.edgeCount, 20_000);
    const shortcuts = network.withBufferAccess(() => {
      const edges = network.edgesView;
      let count = 0;
      for (let edge = 0; edge < network.edgeCount; edge++) {
        const from = edges[edge * 2];
        const to = edges[edge * 2 + 1];
        assert.notEqual(from, to);
        assert.ok(from < 10_000 && to < 10_000);
        const distance = Math.abs(to - from);
        if (Math.min(distance, 10_000 - distance) > 2) count++;
      }
      return count;
    }, { edgesView: true });
    assert.equal(shortcuts, 120);
    assert.equal(network.getNodeStringAttribute('label', 0), 'node-0');
    assert.equal(network.getNodeStringAttribute('label', 9999), 'node-9999');
  } finally {
    network.dispose();
  }
});

test('recriar o exemplo depois de descartá-lo preserva a topologia com seed 1', async () => {
  const first = await createDemoNetwork();
  const expected = first.withBufferAccess(() => Uint32Array.from(first.edgesView), { edgesView: true });
  first.dispose();
  const second = await createDemoNetwork();
  try {
    second.withBufferAccess(() => assert.deepEqual(second.edgesView, expected), { edgesView: true });
  } finally {
    second.dispose();
  }
});

test('lista os atributos escalares públicos presentes na rede', async () => {
  const network = await createDemoNetwork();
  try {
    network.defineNodeAttribute('_internal', AttributeType.Float);
    network.defineNodeAttribute('vector', AttributeType.Float, 3);
    assert.deepEqual(getNodeAttributes(network), ['category', 'label', 'weight']);
    assert.throws(() => getNodeColorMapping(network, '_internal', palette));
    assert.throws(() => getNodeColorMapping(network, 'vector', palette));
    assert.throws(() => getNodeColorMapping(network, 'missing', palette));
  } finally {
    network.dispose();
  }
});

test('category produz oito grupos com cores próprias e mantém a topologia', async () => {
  const network = await createDemoNetwork();
  try {
    const before = network.withBufferAccess(() => Uint32Array.from(network.edgesView), { edgesView: true });
    const mapping = getNodeColorMapping(network, 'category', palette);
    assert.equal(mapping.config.type, 'categorical');
    assert.equal(mapping.config.attributes, 'category');
    assert.equal(mapping.groupCount, 8);
    assert.equal(mapping.groups.length, 8);
    assert.equal(new Set(mapping.groups.map((group) => group.color)).size, 8);
    assert.deepEqual(mapping.groups.map((group) => group.label).sort(), Array.from({ length: 8 }, (_, i) => `category${i + 1}`));
    assert.ok(mapping.groups.every((group) => group.count === 1250));
    network.withBufferAccess(() => assert.deepEqual(network.edgesView, before), { edgesView: true });
  } finally {
    network.dispose();
  }
});

test('weight usa o domínio numérico real e índice restaura o padrão Helios', async () => {
  const network = await createDemoNetwork();
  try {
    const values = network.withBufferAccess(() => Array.from(network.nodeIndices, (id) => network.getNodeAttributeBuffer('weight').view[id]), { nodeIndices: true });
    const weight = getNodeColorMapping(network, 'weight', palette);
    assert.equal(weight.config.type, 'colormap');
    assert.equal(weight.config.attributes, 'weight');
    assert.deepEqual(weight.range, [Math.min(...values), Math.max(...values)]);
    const index = getNodeColorMapping(network, '$index', palette);
    assert.equal(index.config.attributes, '$index');
    assert.equal(index.config.colormap, 'CET_L08-NeonBurst');
    assert.deepEqual(index.config.domain, [0, 10_000]);
  } finally {
    network.dispose();
  }
});

test('atributos de texto com muitos valores não criam mapas ou legendas ilimitados', async () => {
  const network = await createDemoNetwork();
  try {
    const mapping = getNodeColorMapping(network, 'label', palette);
    assert.equal(mapping.groupCount, 10_000);
    assert.equal((mapping.config.domain as number[]).length, 18);
    assert.equal(mapping.groups.length, 19);
    assert.equal(mapping.groups.at(-1)?.label, 'Outros / sem valor');
    assert.equal(mapping.groups.at(-1)?.count, 9982);
    assert.equal(mapping.groups.reduce((total, group) => total + group.count, 0), 10_000);
    assert.equal(network.nodeCount, 10_000);
    assert.equal(network.edgeCount, 20_000);
  } finally {
    network.dispose();
  }
});
