import assert from 'node:assert/strict';
import { test } from 'node:test';
import HeliosNetwork from 'helios-network';
import { articleFromNode, doiUrl, openAlexWorkId, safeWebUrl } from '../src/lib/articleDetails';

test('lê os metadados do vértice e preserva o ID após importação', async () => {
  const network = await HeliosNetwork.fromNodeLinkJSON({ nodes: [
    { id: 'https://openalex.org/W123', title: 'Artigo', doi: 'https://doi.org/10.1234/example', abstract: 'Resumo' },
  ], links: [] });
  try {
    const index = network.withBufferAccess(() => network.nodeIndices[0], { nodeIndices: true });
    const article = articleFromNode(network, index);
    assert.equal(article.id, 'https://openalex.org/W123');
    assert.equal(article.title, 'Artigo');
    assert.equal(article.abstract, 'Resumo');
    network.categorizeNodeAttribute('title', { sortOrder: 'frequency' });
    assert.equal(articleFromNode(network, index).title, 'Artigo');
  } finally { network.dispose(); }
});

test('reconhece identificadores e aceita apenas links seguros', () => {
  assert.equal(openAlexWorkId('https://openalex.org/W123'), 'W123');
  assert.equal(openAlexWorkId('https://evil.test/W123'), null);
  assert.equal(doiUrl('doi:10.1234/test'), 'https://doi.org/10.1234/test');
  assert.equal(doiUrl('javascript:alert(1)'), null);
  assert.equal(safeWebUrl('javascript:alert(1)'), null);
  assert.equal(safeWebUrl('https://name:pass@example.org/'), null);
});
