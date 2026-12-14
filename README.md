# Vertex

O projeto está organizado em dois apps. O frontend usa npm e o backend usa Python com uv.

- `app-frontend/` contém a versão 1.0.0 do frontend aprovada pelo usuário, com React, TypeScript, Vite e Helios.
- `app-backend/` contém a API em Python e FastAPI, com `GET /health`, `POST /api/networks/search`, `POST /api/networks/cluster`, documentação em `/docs` e o modelo de comunidades e rotulagem em `app/ml`.

Os arquivos de referência visual ficam na raiz. O frontend pertence ao npm workspace e usa o `package-lock.json` da raiz. O backend tem seu próprio ambiente `.venv` e lockfile `uv.lock`.

## Instalar

Execute na raiz do projeto.

```sh
npm ci
npm run install:backend
```

## Executar

Frontend em `http://127.0.0.1:5173`.

```sh
npm run dev:frontend
```

Backend em `http://127.0.0.1:8000`, com documentação interativa em `http://127.0.0.1:8000/docs`, em outro terminal.

```sh
npm run dev:backend
```

`npm run dev` também inicia o frontend. Os comandos do backend requerem uv e Python 3.12. Para alterar a porta, execute `uv run --directory app-backend uvicorn app.main:app --host 127.0.0.1 --port 8001 --reload`.

## Executar com Docker

Requer Docker com contêineres Linux e Docker Compose v2. Execute os comandos na raiz do projeto. Não é necessário instalar Node, Python ou uv na máquina hospedeira.

Se a chave já estiver em `app-backend/.env`, use esse arquivo diretamente:

```sh
docker compose --env-file app-backend/.env up --build -d
```

Se estiver no `.env` da raiz, basta:

```sh
docker compose up --build -d
```

Para uma instalação nova, copie `.env.example` para `.env` e preencha `OPENALEX_API_KEY` localmente. Nunca inclua a chave no código. Sem chave, a interface e a importação continuam disponíveis; a pesquisa no OpenAlex informa que falta configurá-la. Variáveis definidas no terminal prevalecem sobre as do arquivo selecionado.

Acesse `http://localhost:8080`. A porta pode ser alterada com `VERTEX_PORT` no arquivo de ambiente selecionado. A publicação é restrita a `127.0.0.1` nesta camada; HTTPS, autenticação e acesso externo serão configurados quando definirmos o deploy.

- `app-frontend/Dockerfile` compila o frontend pelo workspace e pelo lockfile da raiz. A imagem final contém Caddy e os arquivos estáticos, sem Node nem servidor de desenvolvimento.
- `app-backend/Dockerfile` instala as dependências de produção com `uv.lock` e inclui os recursos NLTK na imagem. O processo executa sem recarga automática e sem privilégios de root.
- `docker-compose.yaml` mantém a API na rede interna, aguarda seu healthcheck antes de iniciar o frontend e reinicia os serviços após falhas. Os dois contêineres executam como usuário sem privilégios de root.
- `app-frontend/Caddyfile` encaminha `/api/*`, `/health`, `/docs`, `/redoc` e `/openapi.json` ao backend, preservando os caminhos e o streaming de progresso. O restante é servido como frontend no mesmo endereço.
- `.dockerignore` exclui arquivos de ambiente, dependências locais, caches, testes e referências visuais do contexto de build. A chave é injetada somente no backend, ao iniciar o contêiner.

O build precisa de internet para obter as imagens, dependências e recursos NLTK. Não é necessário baixá-los durante uma geração de rede. Não há volumes de redes nem banco de dados: o processamento permanece em memória. A arquitetura não é fixada no Compose; a execução em ARM precisa ser validada no servidor escolhido.

Comandos de acompanhamento, usando o mesmo `--env-file` da inicialização quando aplicável:

```sh
docker compose ps
docker compose logs -f
docker compose down
```

Após modificar a chave, recrie o serviço com `docker compose up -d --force-recreate backend`, acrescentando o mesmo `--env-file` quando necessário. `restart` sozinho não atualiza as variáveis do contêiner. Após alterar código, execute novamente `up --build -d`.

## Publicar imagens e instalar em outro computador

As imagens usam os nomes `${VERTEX_REGISTRY_IMAGE}/frontend:${VERTEX_VERSION}` e `${VERTEX_REGISTRY_IMAGE}/backend:${VERTEX_VERSION}`. Os valores locais padrão são `vertex` e `0.1.0`. O repositório privado é [LuanF77/vertex](https://github.com/LuanF77/vertex). Para distribuir pelo GitHub Container Registry, usamos `VERTEX_REGISTRY_IMAGE=ghcr.io/luanf77/vertex`, sempre em minúsculas.

O workflow `.github/workflows/publish-images.yaml` constrói as duas imagens para `linux/amd64` e as publica no GHCR ao enviar uma tag como `v0.1.0`, ou ao executar manualmente a ação. A publicação envia apenas o manifesto dessa arquitetura. Ele usa o `GITHUB_TOKEN` temporário do próprio repositório, com `contents:read` e `packages:write`. Um segundo job, em uma máquina limpa e com `packages:read`, baixa as imagens publicadas pelo Compose de instalação, verifica a API e executa o modelo real com dados locais. Não é necessário cadastrar uma chave do OpenAlex nem um token pessoal no workflow. A visibilidade dos pacotes deve ser conferida após a primeira publicação; pacotes novos são privados por padrão no GHCR.

Após criar o repositório remoto e enviar a branch `main`, publique uma versão com:

```sh
git tag v0.1.0
git push origin v0.1.0
```

Espere o workflow concluir antes de instalar. O diretório [`deploy/`](deploy/README.md) contém um Compose independente, sem `build` e sem caminhos para o código-fonte. Entregue ao professor apenas os três arquivos desse diretório; o prefixo do registry já está configurado no arquivo de exemplo. A chave real deve ser preenchida somente no computador que executará o app.

No computador de destino, as operações principais são `docker compose pull` e `docker compose up -d --wait`. Para pacotes privados, conceda acesso de leitura e autentique o Docker com um token classic de escopo `read:packages`. O procedimento completo, incluindo atualização e diagnóstico, está no [guia de instalação](deploy/README.md).

## Verificar e compilar

```sh
npm test
npm run typecheck:backend
npm run build
```

`npm test` executa os testes dos dois apps. `npm run build` gera o frontend em `app-frontend/dist`. `npm run preview` serve esse build e `npm run start:backend` inicia a API em Python.

O desenvolvimento continua em camadas, com revisão do usuário antes de avançar para a próxima. “Gerar rede” pesquisa por tópico em títulos e resumos, autor, instituição, país ou endereço de afiliação no OpenAlex. Autor, instituição e país aceitam várias seleções no mesmo campo, combinadas com OR. Os campos preenchidos são combinados com AND. A coleta percorre todos os cursores da consulta, e a barra mostra a coleta real e as etapas de construção, clusterização e renderização. A rede é apresentada após concluir a coleta. O processamento permanece em memória e requer `OPENALEX_API_KEY` no backend. Veja a preparação e o contrato de streaming no [README do backend](app-backend/README.md).

## Redes de similaridade textual

Na pesquisa, selecione **Similaridade textual** para comparar títulos e resumos disponíveis no OpenAlex. Esta primeira versão usa TF-IDF e cosseno, não BERT: as arestas representam sobreposição de termos, não equivalência semântica. Cada artigo seleciona até 10 vizinhos com cosseno mínimo de 0,20; a união dessas escolhas forma uma rede não direcionada e ponderada. Artigos sem resumo ou conexões são excluídos da visualização, assim como componentes menores. O limite é de 2.000 resultados na consulta completa; use os filtros, incluindo o novo intervalo de anos, para restringi-la. Os parâmetros e a quantidade de resumos ausentes são registrados nos metadados exportados da rede. Limiares e resultados devem ser avaliados para cada área de pesquisa.

## Tempo de Markov

Em **Filtros opcionais**, ajuste o tempo de Markov do Infomap antes de gerar a rede. O valor padrão é 1 e o intervalo aceito é de 0,01 a 100. Valores maiores tendem a gerar comunidades maiores, e valores menores comunidades mais detalhadas; o resultado depende da rede. O controle junto de **Clusterizar rede** permite comparar valores na rede já visualizada sem consultar o OpenAlex novamente. O parâmetro altera a partição em comunidades, não as arestas. O valor usado é registrado nos metadados da rede.

## Detalhes dos artigos

Clique em um nó para abrir o painel de detalhes. Para identificadores de artigos OpenAlex, o Vertex consulta o registro no momento do clique e mostra, quando disponíveis, título, DOI, resumo e links para a página do artigo e o OpenAlex. Cada consulta utiliza a chave e pode consumir créditos da API. O texto completo pode exigir acesso no site da publicação. Redes importadas exibem os atributos disponíveis no arquivo e consultam o OpenAlex quando o nó possui um identificador de obra válido.

## Exploração da rede

Após gerar ou importar uma rede, abra **Explorar e analisar a rede** e clique em **Preparar análise**. Pesquise e filtre por título, DOI, autores, instituições, ano, citações e cluster; clique em **Aplicar à rede** para ocultar os demais nós sem alterar a clusterização. A linha do tempo e os CSVs usam os artigos filtrados. A análise de intermediação usa a rede inteira exibida, não direcionada e sem pesos (limite: 2.000 nós). A comparação de Markov também usa a rede inteira exibida. **Salvar análise** exporta JSON com os filtros e valores de comparação; ao reimportar, abra a análise e aplique os filtros novamente. O arquivo não armazena a chave da API.

### Similaridade semântica opcional

A busca por similaridade oferece TF-IDF ou SPECTER (`sentence-transformers/allenai-specter`). SPECTER usa título e resumo, cosseno mínimo 0,7 e até 10 vizinhos escolhidos por artigo. Os resultados são exploratórios e devem ser avaliados na área de pesquisa. O primeiro uso baixa o modelo e pode demorar; a execução é feita em CPU. O cache no contêiner é temporário e pode ser baixado novamente após recriá-lo.

Para habilitar no Docker, adicione `VERTEX_ENABLE_SEMANTIC=1` ao `.env` e execute `docker compose up --build -d`. A imagem e o download ocupam espaço adicional. Para execução local use `uv sync --directory app-backend --extra semantic` e inicie com `uv run --directory app-backend --extra semantic uvicorn app.main:app --host 127.0.0.1 --port 8000`. Sem a instalação opcional, o modo TF-IDF continua disponível e a API informa que SPECTER não está instalado.

O CSV de artigos inclui o campo `abstract` quando o OpenAlex fornece resumo; o campo fica vazio quando ele não está disponível. Redes geradas antes desta alteração precisam ser coletadas novamente para incluir esses resumos na exportação. Os resumos seguem as condições de uso e disponibilidade da fonte.

## Artigos que citam um pesquisador

Na pesquisa, selecione **Quem cita o autor** e escolha um pesquisador pela sugestão de nome ou ORCID. O Vertex coleta os trabalhos associados ao pesquisador no OpenAlex e procura, em lotes, os trabalhos que citam ao menos um deles. Os citantes duplicados são contados uma vez. Escolha uma rede de citações entre os citantes ou uma rede de similaridade textual entre eles. A pesquisa pode incluir autocitações; filtros de ano, tópico e afiliação aplicam-se aos trabalhos citantes, não à lista dos trabalhos citados. A visualização mantém o maior componente conectado, portanto pode mostrar menos artigos do que foram coletados. A coleta pode ser grande, lenta e consumir créditos; a similaridade continua limitada a 2.000 citantes. O resultado depende da cobertura do OpenAlex e de sua identificação de autores e referências.
