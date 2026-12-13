> O fluxo original continua como busca rápida. Veja o [guia de coleta persistente e similaridade](../VH.md).

# App Backend

Base da API do Vertex em Python 3.12 e FastAPI.

## Estrutura

- `app/main.py` é a entrada da API.
- `app/networks.py` define o contrato JSON e converte as redes em memória.
- `app/openalex.py` busca sugestões de autores e instituições, percorre os cursores da busca de artigos e constrói a rede de citações.
- `app/ml/apply_bardosova.py` detecta comunidades com Infomap e calcula seus rótulos.
- `app/ml/word_lemmatizer.py` prepara e tokeniza os textos em inglês.
- `app/ml/treatments.py` normaliza títulos e resumos invertidos do OpenAlex.
- `app/ml/files/` contém as palavras ignoradas e o dicionário de substituições.
- `tests/` contém os testes da API e do modelo.
- `pyproject.toml` e `uv.lock` definem as dependências e suas versões.

## Executar

Na raiz do projeto, com uv instalado, execute os comandos abaixo.

```sh
npm run install:backend
npm run dev:backend
```

O servidor atende em `http://127.0.0.1:8000`, com documentação interativa em `http://127.0.0.1:8000/docs` e o schema em `/openapi.json`.

Também é possível executar diretamente dentro de `app-backend`.

```sh
uv sync --locked
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

`GET /health` responde com HTTP 200 e `{"status":"ok","service":"app-backend"}`.

## Preparar o modelo

As dependências do modelo estão em `pyproject.toml` e `uv.lock`. Após instalar o backend, baixe os recursos de inglês do NLTK uma vez, a partir da raiz do projeto:

```sh
uv run --directory app-backend python -m nltk.downloader -d .nltk_data stopwords wordnet punkt_tab averaged_perceptron_tagger_eng
```

Os dados ficam em `app-backend/.nltk_data`, ignorado pelo controle de versão. O processamento não faz downloads automáticos; se faltar um recurso, o erro informa o comando de preparação.

## Executar o modelo

`apply_bardosova` recebe um `igraph.Graph` com o atributo de vértice `title` (texto em inglês ou `None`) e as arestas já construídas. A função encontra comunidades pela estrutura da rede e usa os títulos para nomeá-las; ela ainda não busca papers nem transforma textos em arestas.

Exemplo executado dentro de `app-backend`:

```python
import igraph as ig

from app.ml.apply_bardosova import apply_bardosova

graph = ig.Graph(n=3, edges=[(0, 1), (1, 2)])
graph.vs["id"] = ["paper-1", "paper-2", "paper-3"]
graph.vs["title"] = [
    "Neural networks for image classification",
    "Deep learning for image recognition",
    "Applications of computer vision",
]

result = apply_bardosova(graph)
print(result.vs["ClusterIndex"])
print(result.vs["ClusterName"])
```

O resultado é uma cópia do grafo com `ClusterIndex` e `ClusterName` nos vértices. Os atributos e identificadores são preservados, e o grafo de entrada não é alterado. A rede permanece em memória: o modelo não recebe um caminho nem grava arquivos.

Mantidos os padrões do modelo original:

- Maior componente conectado fraco; use `use_major_component=False` para manter todos os componentes e nós isolados.
- Fluxo não direcionado do Infomap, inclusive quando o grafo de entrada é direcionado; 100 tentativas e tempo de Markov 1.
- Rotulagem pelos **títulos**, com lematização em inglês, remoção de stopwords e termos ignorados, até trigramas e até dez palavras-chave por comunidade.
- Importância dos termos pela diferença entre a frequência relativa dentro e fora da comunidade; nomes limitados a 150 caracteres.

A semente padrão agora é fixa (`seed=123`) e os empates na escolha de palavras têm ordem estável. Para usar pesos, passe o nome do atributo de aresta, por exemplo `weights="weight"`. Cada aresta é adicionada uma única vez; pesos zero são ignorados na detecção, e negativos ou não finitos são rejeitados.

Os nomes antigos `ApplyBardosova`, `WordLemmatizer` e `Treat` continuam disponíveis para chamadas existentes. A aplicação retorna o grafo anotado em vez de uma string vazia. `output_path`, `save_network` e a variável `SAVE_FILE_REPOSITORY` não fazem parte do fluxo atual. A persistência de redes por usuário será implementada em uma camada futura.

O dicionário `replaceDictionary.txt` aceita uma substituição por linha no formato `termo<TAB>substituição`. `ignoreSet.txt` aceita uma palavra ou expressão por linha. Os caminhos são relativos ao pacote, sem dependência de diretórios pessoais.

## Clusterizar pela API

`POST /api/networks/cluster` recebe uma rede node-link e devolve diretamente a rede clusterizada no mesmo formato, com `ClusterIndex` e `ClusterName` nos nós. Não há arquivo intermediário nem URL de arquivo para o Helios abrir.

```json
{
  "network": {
    "directed": false,
    "nodes": [
      {"id": "paper-1", "title": "Neural networks"},
      {"id": "paper-2", "title": "Deep learning"}
    ],
    "links": [{"source": "paper-1", "target": "paper-2", "weight": 1.0}]
  },
  "weights": "weight",
  "use_major_component": true
}
```

`weights` é opcional e assume `null`; `use_major_component` assume `true`. Nós sem arestas são removidos e apenas o maior componente conectado fraco é clusterizado, preservando todos os seus clusters. A opção explícita `false` mantém os demais componentes na resposta da API; a interface sempre exibe apenas o maior componente. Os IDs devem ser únicos e do tipo inteiro ou texto, e os extremos das arestas devem existir. A direção, os IDs e os atributos de dados são preservados. A ordem dos extremos pode ser normalizada pelo igraph em redes não direcionadas. Títulos ausentes viram `None`; nesse caso as comunidades recebem apenas seus identificadores alfabéticos.

Entradas inválidas retornam HTTP 422. A indisponibilidade do modelo retorna HTTP 503, com orientação para verificar a preparação do NLTK. A rota usa uma função síncrona, executada pelo FastAPI fora do loop assíncrono.

## Pesquisar no OpenAlex

`POST /api/networks/search` executa o fluxo completo, sem gravar a rede:

```json
{"query": "(cancer OR tumor) AND \"machine learning\"", "country_codes": ["BR", "PT"], "address": "\"São Paulo\" OR Lisboa"}
```

Envie pelo menos um critério. Os campos preenchidos são combinados com AND no nível do artigo. Os valores da mesma lista são combinados com OR. Cada lista aceita de 1 a 100 valores, seguindo o limite de OR por filtro do OpenAlex.

| Campo | O que pesquisa no OpenAlex |
| --- | --- |
| `query` | Títulos e resumos via `search.title_and_abstract`, preservando operadores e aspas. |
| `author_ids` | IDs de autores no OpenAlex, por exemplo `["A5023888391", "A5086928770"]`. |
| `institution_ids` | IDs de instituições da afiliação, por exemplo `["I63966007"]`. |
| `country_codes` | Códigos ISO dos países da afiliação, por exemplo `["BR", "PT"]`. |
| `address` | Texto original da afiliação, como cidade, departamento ou nome publicado da instituição. |

Autor e instituição também aceitam URLs completas dos respectivos IDs. Para encontrá-los por nome, use `GET /api/networks/search/suggestions/authors?q=...` ou `GET /api/networks/search/suggestions/institutions?q=...`. As sugestões de autores também aceitam ORCID. Os resultados incluem `id`, `display_name` e, quando disponível, `hint` com contexto para identificá-los.

Para clientes que enviam um único valor, `author_id`, `institution_id` e `country_code` continuam disponíveis. Use um formato por campo na mesma consulta.

A coleta no endpoint `/works` começa com `cursor=*` e segue `next_cursor` até seu encerramento, em páginas de até 100 artigos. Quando existem filtros de autoria ou afiliação, `graph.search_filters` registra os valores usados.

Cada nó representa um artigo que corresponde aos critérios de busca. Cada aresta direcionada representa uma citação registrada em `referenced_works`, do artigo que cita para o citado, quando ambos pertencem aos resultados. Referências externas, autorreferências e arestas repetidas são descartadas. Todos os artigos são coletados antes da clusterização do maior componente conectado fraco. A seleção considera a quantidade de nós e ignora a direção das arestas para determinar a conectividade. A rede preserva as direções originais e todos os clusters desse componente.

O Infomap mantém o fluxo não direcionado e a rotulagem pelos títulos. O resultado final é `NetworkData`, com os atributos bibliográficos, `ClusterIndex`, `ClusterName` e metadados em `graph`: consulta, escopo, `total_results` e `collected_papers` (todos os artigos coletados), `plotted_papers` (nós do maior componente), `isolated_papers` (artigos sem arestas excluídos), `disconnected_papers` (artigos em componentes menores excluídos), grupos, instante da consulta e `collection_complete=true`. A soma de `plotted_papers`, `isolated_papers` e `disconnected_papers` corresponde à quantidade coletada. Redes sem nenhum nó com arestas retornam erro 422 com mensagem explicativa. Campos bibliográficos ausentes são omitidos do JSON, em vez de enviados como `null`, para compatibilidade com a inferência de atributos do Helios.

A resposta da busca é **`application/x-ndjson`**, com um evento JSON por linha:

```json
{"type":"progress","stage":"collecting","completed":0,"total":null}
{"type":"progress","stage":"collecting","completed":100,"total":1200}
{"type":"progress","stage":"building","completed":null,"total":null}
{"type":"progress","stage":"clustering","completed":null,"total":null}
{"type":"progress","stage":"transferring","completed":null,"total":null}
```

Ao concluir, envia `{"type":"network","network":{...}}`. Se ocorrer uma falha após iniciar o streaming, envia `{"type":"error","status":429,"message":"..."}` em vez da rede. O frontend só renderiza após receber o resultado completo e validar suas contagens. Uma transmissão truncada, cursor repetido, página inválida ou coleta abaixo do total informado encerra a operação com erro. Nenhuma página isolada é usada como resultado definitivo.

A coleta tem contagem e percentual reais. Construção, clusterização, transferência e preparação do Helios usam barra indeterminada, pois essas fases não fornecem um percentual intermediário. Não são usados percentuais simulados. O cancelamento fecha a requisição; uma operação nativa de ML já em execução pode precisar terminar antes de liberar seus recursos. Não há fila persistente, arquivo intermediário nem armazenamento das redes por usuário.

### Pausas e consumo do OpenAlex

Um HTTP 429 é classificado a partir da mensagem/código e dos cabeçalhos devolvidos pelo serviço. Franquia diária esgotada encerra a operação com `kind=daily_budget`, sem novas tentativas automáticas. Para bloqueios temporários, a coleta aguarda e repete **somente o cursor bloqueado**, preservando os artigos anteriores na memória da mesma execução.

O intervalo segue `Retry-After` em segundos ou data HTTP. Se esse cabeçalho não for válido, bloqueios de frequência reconhecidos usam espera progressiva de 5, 10, 20, 40 e 60 segundos; uma restrição de conta nova usa 300 segundos como espera inicial conservadora. São permitidas até cinco retomadas por página. Bloqueios sem motivo reconhecível nem intervalo informado não são tratados como uma franquia diária confirmada: terminam com `kind=unknown_rate_limit`. Não há redução do número de artigos.

Durante a espera, eventos `stage=waiting` informam a contagem preservada, o motivo, `retry_at` e `retry_after`, com atualizações no máximo a cada 15 segundos. Essas atualizações não fazem chamadas ao OpenAlex. O cancelamento continua disponível.

O campo `usage` acompanha o progresso e os erros, e o resultado final guarda `graph.openalex_usage`: `requests`, `pages`, `credits` e `credits_complete`. `credits` soma apenas o cabeçalho `X-RateLimit-Credits-Used` recebido; se ele faltar ou for inválido, o total é marcado como parcial. Não se estima uma cobrança em dólares nem se presume que esse valor seja o total da conta. Outras execuções e acessos pelo site não entram nesse contador.

Preservação em memória não é um checkpoint persistente: cancelar, fechar a conexão ou reiniciar o backend encerra a execução. Uma nova pesquisa começa novamente; a retomada automática de um bloqueio temporário acontece dentro da requisição ainda aberta.

Consulta inválida retorna HTTP 422, e chave ausente retorna HTTP 503 antes do streaming. Depois de iniciado, os erros são comunicados no evento `error`: sem resultados, 404; consulta recusada, 422; limite do OpenAlex, 429; coleta incompleta ou conexão externa inválida, 502; acesso ou modelo indisponível, 503; timeout por chamada externa, 504. O timeout de cada página é de 30 segundos; não é um timeout global de coleta. Os testes simulam o serviço externo, incluindo mais de 10 mil registros e falha depois da primeira página.

O servidor de publicação deve permitir respostas longas em streaming e desativar o buffering deste endpoint. A aplicação envia `Cache-Control: no-store` e `X-Accel-Buffering: no`. O uso não tem limite artificial de artigos; continua sujeito à franquia e disponibilidade do OpenAlex e à memória da máquina e do navegador.

### Chave para paginação completa

A paginação por cursor após a primeira página exige uma chave do OpenAlex. Há uma chave gratuita e franquia diária; possuir a chave não implica contratar um plano pago. Configure `OPENALEX_API_KEY` em `app-backend/.env`:

```dotenv
OPENALEX_API_KEY=
```

O backend carrega o arquivo ao iniciar, independentemente do diretório do terminal. Também aceita `.env` na raiz do projeto como alternativa. A prioridade é: variáveis já definidas no processo, `app-backend/.env` e `.env` da raiz. Reinicie o backend após alterar o arquivo. O carregamento não ocorre ao importar os módulos nem durante os testes, que substituem o leitor por uma função controlada.

A chave é enviada por `Authorization: Bearer`, não é enviada ao frontend nem incluída na URL da requisição. Os arquivos `.env` estão ignorados pelo controle de versão. Nenhum endpoint expõe seu conteúdo.

Referências: [busca e operadores](https://help.openalex.org/api/searching/), [citações e cobertura](https://help.openalex.org/data/works/citations/), [autenticação](https://help.openalex.org/api/authentication/). Persistência por usuário e outras camadas aguardam revisão.

## Verificar

```sh
uv run pytest
uv run pyright --project ../pyrightconfig.json
```

Os testes automatizados usam um contexto de tokenização controlado e não precisam baixar os recursos do NLTK. Eles exercitam o Infomap real, o alinhamento dos vértices, pesos, rótulos, casos vazios, tratamento de textos e o contrato JSON da API, incluindo a ausência de arquivos gerados.

`pyrightconfig.json`, na raiz, seleciona `app-backend/.venv` e verifica o código e os testes em modo `standard`. O VS Code/Pylance usa o mesmo interpretador pelo arquivo `.vscode/settings.json`. Na raiz também é possível executar `npm run typecheck:backend`.
