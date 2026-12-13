# Vertex · Size Optimization

## Escolha da versão e dos dados

Esta edição combina a branch rede-similaridade e o processamento VH. O projeto Compose se chama vertex-size-optimization, com volume próprio. O histórico da instalação anterior não é migrado. Para manter ambas em execução, use VERTEX_PORT=8081 no novo .env e acesse http://localhost:8081. Se preferir a porta padrão, interrompa a instalação anterior com docker compose stop na pasta dela. Preserve o volume antigo.

## Primeira execução

Extraia o ZIP. A raiz do repositório deve conter este arquivo, as duas pastas de aplicação, os arquivos de dependências e o Compose. Preserve os arquivos ocultos de configuração. A publicação de imagens em GitHub Actions é opcional. Confira a visibilidade dos pacotes antes de criar tags de versão.

1. Copie `.env.example` para `.env` na raiz. No Linux ou WSL, use `cp .env.example .env`.
2. Preencha `OPENALEX_API_KEY` localmente. Mantenha o arquivo fora do Git. Defina uma porta diferente em `VERTEX_PORT` se já usa a 8080.
3. Execute `docker compose up --build -d` e abra [localhost:8080](http://localhost:8080).
4. Para interromper os serviços preservando os dados, use `docker compose down`. O volume nomeado `vh-data` guarda as coletas. A opção `-v` exclui esse volume.

Para desenvolvimento sem Docker, instale Node 22 ou 24, Python 3.12 e uv. Na raiz, execute:

```sh
npm ci
npm run install:backend
uv run --directory app-backend python -m nltk.downloader -d .nltk_data stopwords wordnet punkt_tab averaged_perceptron_tagger_eng
npm run start:backend
```

Em outro terminal, execute `npm run dev:frontend` e abra [localhost:5173](http://localhost:5173). O NLTK exige recursos confiáveis e pode recusar downloads atrás de um proxy. Nesse caso, instale os pacotes oficiais do NLTK em um ambiente de confiança e copie a pasta de recursos para `app-backend/.nltk_data`.

## Redes disponíveis

Escolha **Citações** ou **Similaridade textual** na tela principal. Em **Filtros opcionais** informe ano inicial e final, inclusive, de 1800 a 2100. Os anos podem ser omitidos. Combine esses filtros com tópico, autores, instituição, país ou afiliação. O ano da publicação também pode ser filtrado na análise da rede já carregada.

O TF-IDF está incluído. Para habilitar SPECTER no Docker, defina VERTEX_ENABLE_SEMANTIC=1 no .env e execute novamente `docker compose up --build -d`. O primeiro uso requer download do modelo. A execução usa CPU. Para instalação local sem Docker, siga a seção de similaridade semântica do README.

Na coleta persistente, a similaridade considera título e resumo de documentos com resumo utilizável. O campo escolhido para palavras-chave modifica apenas os rótulos. O padrão é cosseno mínimo de 0,20 para TF-IDF ou 0,70 para SPECTER, com até 10 vizinhos escolhidos por trabalho. O grafo usa a união dos pares, portanto o grau final pode exceder esse valor. O Infomap usa pesos e fluxo não direcionado.

O tamanho de bloco indica o máximo de linhas por multiplicação. O sistema pode reduzi-lo em corpora grandes. Comece com 128 e diminua se a memória estiver limitada. Os blocos reduzem o pico de armazenamento das similaridades, mas a quantidade de comparações ainda pode ser quadrática. O servidor reutiliza as arestas compatíveis e os vetores SPECTER completos. Uma interrupção durante a construção das similaridades requer repetir a parte inacabada. Uma sub-rede usa o subgrafo induzido da análise original.

A opção **Explorar e analisar a rede** mantém os filtros de autores, instituições, título, DOI, ano, citações e comunidades, além da linha do tempo e da comparação de Markov. O cálculo de intermediação do painel continua limitado a 2.000 nós.

## Fluxo de pesquisa

Em **Gerar rede**, confira os filtros e escolha **Iniciar nova coleta**. O autocompletar usa a chave do servidor. Durante a execução, acompanhe a coleta no histórico. Quando terminar, clique em **Visualizar rede no HeliosWeb**.

- **Conta OpenAlex** aceita chaves temporárias. Deixe em branco para usar o servidor. Apenas contas preenchidas permitem consultar saldos. Selecione uma conta pessoal para estimar o custo e iniciar a coleta com ela. Ao fechar o painel, as chaves são descartadas no navegador. Se precisar retomar a coleta, informe a chave novamente.
- **Estimar custo** faz uma consulta adicional e não reserva saldo. A estimativa multiplica o número previsto de páginas de até 100 trabalhos pelo preço unitário configurado. Ajuste VH_SEARCH_USD e VH_FILTER_USD conforme a sua conta. Repetições e a própria prévia ficam fora do valor indicado.
- **Coletas e análises** abre o histórico da sessão do navegador. Fechar o painel ou a aba mantém o processamento no servidor. A pausa é cooperativa e pode aguardar o final de uma etapa, inclusive o Infomap. Após reiniciar o backend, selecione a coleta e clique em **Retomar coleta**. A integridade das páginas é conferida por SHA-256. Uma página ausente ou alterada provoca nova busca a partir do último cursor íntegro. A API pode mudar entre consultas. Se faltarem IDs únicos, o sistema interrompe a análise.
- **Configurações avançadas** permite escolher títulos e resumos, fluxo para citações, tempo de Markov, semente, palavras por grupo e termos excluídos. O sistema usa a componente gigante, contagem automática, 100 execuções do Infomap, n-gramas de 1 a 3, limpeza de HTML, remoção de stopwords e lematização.
- As configurações ficam ocultas após o início da coleta. Para analisar outra comunidade separadamente, abra sua linha e escolha a reclusterização. A análise de arquivo local continua disponível em **Coletas e análises** depois da importação.
- **Comunidades** lista os grupos por tamanho. Escolha um para ver trabalhos ordenados por citações, consultar resumos, destacar os nós ou exportar o grupo. No destaque, as demais comunidades são reunidas visualmente. Os rótulos originais continuam na coleta. A visualização leve omite resumos. Para analisar novamente o corpus completo com resumos, use a entrada do histórico.

## Método e dados

O grafo de citações armazena citações direcionadas entre IDs únicos, sem laços nem repetição de pares. A componente gigante usa conectividade fraca. O Infomap usa por padrão fluxo não direcionado, semente 123, tempo de Markov 1 e 100 tentativas. Se o Helios não aceitar todas as categorias, a visualização recorre ao índice numérico.

O processamento conta a presença de cada termo uma vez por trabalho. Título e resumo são tokenizados separadamente. O ranking usa a proporção de documentos com o termo no grupo menos a mesma proporção fora dele. Empates usam ordem alfabética. A cobertura indica quantos trabalhos do recorte têm resumo reconstruído. Resumos ausentes não são inventados.

As duas modalidades gravam as contagens por grupo em SQLite para reutilização. RAM acumula as frequências globais em memória e SQLite as agrega em disco. Os lotes textuais de 256 trabalhos são confirmados junto com o progresso e podem ser retomados com a mesma configuração. O modo automático usa uma heurística de volume textual, orçamento VH_RAM_MB e limites de cgroup quando disponíveis. Esse orçamento não limita a memória do grafo, do Infomap ou do navegador.

| Saída | Conteúdo |
|---|---|
| JSON e XNET | Grafo analisado ou comunidade, atributos, rótulos e resumos |
| CSV | Metadados por trabalho |
| XLSX | Resumo e uma aba por comunidade. Para milhares de grupos ou textos maiores que o limite de célula do Excel, prefira JSON ou CSV |
| TXT | Título e resumo por linha, separados por barra vertical |
| SQLite | Corpus, seleção, arestas e frequências para auditoria |
| JSONL | Páginas do corpus de origem com os campos selecionados da API, inclusive para uma sub-rede |
| PNG | Imagem do Helios pelo botão na visualização |

## Operação e privacidade

Use uma instância do backend com **um worker Uvicorn** e uma fila de coletas. A pasta local é collections, configurável por VH_DATA. Faça backup do volume com o serviço parado. Confira o espaço em disco disponível antes de grandes buscas. A exclusão de uma coleta é permanente. Cópias ou sub-redes existentes preservam as páginas de origem.

O identificador aleatório em localStorage dá acesso ao histórico daquele navegador e origem. Limpar o armazenamento ou trocar de domínio perde esse vínculo. Não compartilhe o identificador. Esse recurso não oferece login institucional nem recuperação de conta. O Compose expõe o frontend em localhost. Para uso em rede, configure autenticação, HTTPS, limites de acesso e proteção dos cabeçalhos no proxy. Servir a aplicação em um repositório privado, por si só, não controla o acesso ao servidor.


Consulte [Mudanças e testes](MUDANCAS.md) para os resultados de validação.
