import assert from 'node:assert/strict';
import { test } from 'node:test';
import { analysisCsv, ARTICLE_COLUMNS } from '../src/lib/analysisCsv';

test('CSV de artigos inclui resumo, aspas e valores ausentes', async () => {
  const text = await analysisCsv([{ id: 'W1', title: 'Artigo', abstract: 'Um resumo, com "aspas".' }, { id: 'W2', title: 'Sem resumo' }], ARTICLE_COLUMNS).text();
  assert.match(text, /"abstract"/);
  assert.match(text, /"Um resumo, com ""aspas""\."/);
  assert.match(text, /"W2","Sem resumo","",""/);
});
