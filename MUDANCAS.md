# Vertex Size Optimization

## Comparação dos fluxos

| Recurso | Vertex main | VH anterior | Branch de similaridade | Versão integrada |
|---|---|---|---|---|
| Citações e comunidades Infomap | Sim | Sim | Sim | Sim |
| Anos inicial e final na consulta | Não | Não | Sim | Sim |
| TF-IDF e SPECTER opcional | Não | Não | Sim | Sim |
| Análise interativa, linha do tempo e filtros por autoria | Não | Não | Sim | Sim |
| Histórico, JSONL e retomada por cursor | Não | Sim | Não | Sim |
| Contagens documentais em SQLite e retomada da tokenização | Não | Sim | Não | Sim |
| Reanálise, cópias e sub-redes persistentes | Não | Sim | Não | Sim |
| Similaridade por blocos, limiar e vizinhança editáveis | Não | Não | Não | Sim |
| Cache de pares e de vetores SPECTER | Não | Não | Não | Sim |

A base do código foi o arquivo vertex-rede-similaridade.zip. A tela inicial preserva os filtros da branch. Depois de clicar em Gerar rede, escolha a busca rápida original ou o fluxo persistente. Em redes persistentes, a consulta de detalhes dos nós usa o acervo local. O painel de comunidades oferece JSON, XNET, CSV, XLSX e TXT por grupo ou recorte, além de SQLite e JSONL para a coleta. A imagem PNG é exportada pelo Helios.

A versão integrada acrescenta collections_api.py, research.py, block_similarity.py e exports.py no backend. A interface inclui Research.tsx, integrada à busca e ao painel Helios. Os dois arquivos Compose usam um volume próprio. Os pacotes NumPy, SciPy e XlsxWriter estão declarados em pyproject.toml e uv.lock.

## Verificações

- 155 testes Python e 43 testes do frontend passaram. Os comandos na raiz são `npm test`, `npm run typecheck:backend` e `npm run build`.
- Teste no Chromium com resposta simulada do OpenAlex, filtro de 2020 a 2025, tempo de Markov 1,4 e TF-IDF. A rede chegou ao Helios com 10 nós e 45 arestas. O painel de exploração aceitou o filtro por autor.
- Em um conjunto de 31 trabalhos, os pares e pesos do TF-IDF coincidiram com a função original para blocos de 1, 7 e 64 linhas. O teste inclui um registro sem resumo.
- Reimportação manual do JSON e do XNET no Helios com 10 nós e 45 arestas, incluindo atributos de peso e resumo.
- O teste de SPECTER simulou o codificador e verificou a reutilização dos vetores. A execução real com o modelo, o acesso ao OpenAlex com uma chave válida, a publicação em GitHub e a execução dos contêineres Docker não fizeram parte dos testes.

## Ensaio sintético do TF-IDF

| Registros | Implementação | Pares | Segundos |
|---:|---|---:|---:|
| 2.000 | Fluxo rápido original | 14.870 | 2,191 |
| 2.000 | Blocos | 14.870 | 0,125 |
| 10.000 | Blocos | 61.850 | 1,423 |

Cada linha corresponde a uma execução local com títulos e resumos sintéticos curtos. A medição começa com os dados disponíveis em memória para o original e em SQLite para os blocos. O fluxo original cria também os objetos do modelo da API. Os tempos não medem coleta, processamento linguístico, Infomap, transferência ou renderização e não permitem prever o desempenho para uma base real.

```sh
uv run --directory app-backend python benchmark_similarity.py 2000 --original
uv run --directory app-backend python benchmark_similarity.py 2000
uv run --directory app-backend python benchmark_similarity.py 10000
```

O TF-IDF mantém a frequência logarítmica, IDF suavizado e normalização L2 da branch. A matriz de documentos é esparsa. Apenas os escores de um bloco são calculados por vez. O algoritmo seleciona os vizinhos por partição, desempata por ordem do documento e grava pares únicos em SQLite. A implementação SPECTER grava os vetores normalizados em arquivo mapeado em memória. Os dois métodos continuam exatos quanto à busca dos vizinhos nos vetores calculados, sujeitos à precisão numérica. A ordem dos termos e a aritmética de ponto flutuante podem afetar empates próximos do limiar.
