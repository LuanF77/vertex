> O fluxo original continua como busca rápida. Veja o [guia de coleta persistente e similaridade](../VH.md).

# App Frontend — Vertex 1.0.0

Primeira versão do frontend aprovada pelo usuário. Implementada em React, TypeScript, Vite e CSS comum, com identidade visual azul e background espacial. O desenvolvimento continua em camadas, com revisão do usuário antes de avançar.

## Executar

Na raiz do projeto, execute os comandos abaixo.

```sh
npm ci
npm run dev:frontend
```

Abra a URL local informada pelo Vite. Para verificar os tipos e gerar a versão de produção:

```sh
npm run build --workspace app-frontend
```

## Camadas

1. Background e estrutura mínima — aprovados.
2. Cabeçalho e identidade Vertex — aprovados.
3. Pesquisa e painel no estado inicial — aprovados.
4. Helios integrado, exemplo oficial 3D, atributos e importações — aprovados.
5. Exportações JSON/PNG, fundos, legenda, importação por arrastar e soltar e identidade visual azul — aprovados.

Aprovar uma camada não autoriza executar automaticamente todas as seguintes.

## Background

Imagem aprovada pelo usuário, gerada com ImageGen a partir das duas referências visuais. Arquivo: `src/assets/space-background.png`.

Brief utilizado: fundo espacial em proporção 4:3, espaço azul-marinho escuro, nebulosas azuis e violetas nas bordas, estrelas, conexões discretas, galáxia no canto superior direito e horizonte de planeta no canto inferior esquerdo. Centro amplo e escuro para os futuros componentes; sem textos, marca, painéis ou controles.

O CSS aplica uma sobreposição escura leve e ajusta o recorte em celulares. O fundo é estático.

## Cabeçalho

Marca Vertex com mini rede em SVG, Home ativa, navegação e perfil. Os itens de futuras telas e o perfil estão desabilitados; seus nomes acessíveis e descrições indicam a indisponibilidade. No menu compacto, os itens futuros também exibem “Em breve”.

Até 1100 px de largura, a navegação passa para um menu expansível, com estado acessível e fechamento por Escape, pelo botão ou ao mover o foco para fora do cabeçalho.

## Pesquisa e estado inicial

Formulário com campo de pesquisa rotulado, botão “Gerar rede” e painel translúcido com ilustração em SVG e orientações da referência. Até 600 px de largura, os controles ficam empilhados e o painel recebe espaçamentos e tipografia menores.

Escolha **Por tópico** para pesquisar títulos e resumos, **Por autor** para selecionar um ou mais perfis por nome ou ORCID, ou **Por afiliação** para pesquisar por instituição, país ou endereço. Cada modo exige pelo menos um de seus critérios principais e guarda seu rascunho ao alternar entre opções. Em **Filtros opcionais**, você pode combinar os demais critérios. As seleções do mesmo campo usam OR, e os campos preenchidos usam AND.

O envio por Enter ou pelo botão “Gerar rede” envia os critérios do modo ativo para `POST /api/networks/search`. A coleta percorre todos os cursores, e a rede clusterizada é recebida em memória após a coleta completa.

A ajuda expansível “Como pesquisar: AND, OR e aspas” explica operadores em maiúsculas, AND implícito, precedência, aspas e parênteses, com exemplos e link para a documentação oficial. O texto é encaminhado sem reescrever os booleanos.

Cada nó é um artigo encontrado pela consulta; as arestas são citações registradas entre esses artigos. Todos os artigos são coletados, mas apenas o maior componente conectado é mantido para clusterização e plotagem, com todos os seus clusters. O painel distingue a quantidade coletada, a exibida, os isolados excluídos e os artigos excluídos por pertencerem a componentes menores. A cor inicial e a legenda usam `ClusterName`; DOI, ano, citações recebidas e tópico acompanham os dados. Não são acrescentadas referências para fora dos resultados da consulta. Redes importadas também são reduzidas ao maior componente antes da plotagem. A conectividade é fraca: nós com apenas arestas de entrada permanecem ligados à rede principal. Se nenhum nó possuir arestas, é exibida uma mensagem.

A barra acompanha eventos NDJSON reais: coleta por páginas com contagem/total e percentual, seguida de construção, clusterização, recebimento e preparação 3D. As etapas sem percentual mensurável usam barra indeterminada. “Cancelar geração” aborta a requisição e retorna ao estado inicial. Uma falha, stream truncado ou metadados de coleta incompleta não exibem uma rede parcial como definitiva. A interface informa quando falta configurar a chave do OpenAlex no backend.

Se o OpenAlex solicitar uma pausa temporária, a barra mantém a contagem coletada e mostra o horário previsto de retomada. O backend repete o mesmo cursor; o frontend não inicia outra pesquisa. Uma franquia diária esgotada recebe uma mensagem distinta. Requisições, páginas e créditos reportados aparecem durante a geração, no resultado e em erros. Créditos ausentes são indicados como indisponíveis ou parciais; o indicador representa somente a execução atual, sem estimar o valor da conta em dólares.

## Importar rede

“Importar rede” fica dentro da área de plotagem e abre o seletor de arquivos locais. Também é possível arrastar e soltar um arquivo `.xnet`, `.bxnet` ou `.json` nessa área, tanto no estado inicial quanto com uma rede aberta. O destaque do arraste pode ser cancelado com Escape. A importação recebe um arquivo por vez e fica indisponível durante o carregamento. O arquivo é lido no navegador pelos leitores nativos `HeliosNetwork.fromXNet`, `fromBXNet` e `fromNodeLinkJSON`, sem envio a um backend.

JSON usa o formato node-link: uma lista `nodes` e uma lista `links` (ou `edges`) com `source` e `target`. `tests/fixtures/rede-exemplo.json` é um exemplo mínimo; há também arquivos XNET e BXNET equivalentes nessa pasta.

Importar substitui a visualização atual. O painel mostra o nome do arquivo e as contagens reais de nós e arestas. Seus atributos públicos ficam disponíveis em “Aparência → Nós → Atributo dos nós”, incluindo os grupos para coloração. O layout continua 3D, com nós uniformes e controles de arestas.

Redes menores que o exemplo recebem uma escala maior de posições no layout para manter os nós pequenos na tela, preservando seu tamanho uniforme.

Arquivos vazios, sem nós, ilegíveis, com extensão incompatível ou conteúdo inválido exibem uma mensagem. É possível tentar novamente ou selecionar outro arquivo, inclusive repetir o mesmo arquivo. “Gerar rede” substitui a visualização pelo resultado de uma pesquisa no OpenAlex.

## Rede Helios

Integração local de `helios-web` 0.10.9 com `helios-network` 0.10.4. Os módulos gráficos são carregados sob demanda. A rede reproduz o exemplo inicial de https://heliosweb.io/app/ e de `helios-web/docs/app/main.js`: Watts–Strogatz com 10.000 nós, 20.000 arestas, nível de vizinhança 2, probabilidade de reconexão 0,006 e seed 1. O gerador é o próprio `HeliosNetwork.generateWattsStrogatz`.

O layout de forças é nativo, em 3D, com perspectiva e os parâmetros do exemplo oficial. Os nós têm tamanho constante 8 e a paleta padrão CET L08 NeonBurst por índice. As arestas herdam as cores dos nós, com espessura e opacidade padrão do Helios; não há nós centrais ampliados, layout conceitual fixo ou rótulos permanentes.

O frontend trata os estados vazio, carregando, pronto e erro. Enquanto carrega, o campo e o botão ficam desabilitados e envios duplicados são ignorados. Falhas de inicialização e perda do contexto WebGL exibem uma mensagem com nova tentativa. Reenviar a pesquisa substitui a visualização anterior e libera seus recursos; o componente também faz a limpeza ao desmontar. O Helios acompanha o tamanho do contêiner com seu próprio ResizeObserver.

Arraste para girar em 3D, use Shift + arrastar para deslocar, e a roda do mouse ou gesto de pinça para ampliar. “Enquadrar rede” restaura o enquadramento. No painel “Aparência”, a seção “Arestas” permite alternar entre cores dos nós e cor única e ajustar espessura e opacidade em tempo real, pelas APIs nativas de mapeamento/aparência do Helios.

Na seção “Nós”, o seletor “Atributo dos nós” lista os atributos escalares públicos encontrados na rede, além do índice padrão do Helios. No exemplo atual, `category` distingue oito grupos por cores e mostra a legenda com suas contagens; `weight` usa uma escala contínua; `label` permite mapear os identificadores de texto. Selecionar “Índice (padrão Helios)” restaura a paleta original por índice.

A plotagem exibe uma legenda SVG nativa do Helios no canto superior direito, independente de “Aparência” estar aberto. O título acompanha o nome do atributo escolhido; categorias mostram valores e cores, e atributos numéricos mostram a escala contínua. A legenda é informativa e não altera a seleção de nós. O índice padrão não exibe legenda. O PNG inclui essa mesma legenda junto da rede e do fundo ativo.

Em “Aparência → Visualização → Fundo da rede”, é possível alternar entre “Padrão (espacial)” e “Branco”. A mudança afeta somente a área de visualização, sem reconstruir a rede, alterar as cores dos grupos ou reiniciar a câmera. O padrão combina a imagem espacial aprovada com os tons do painel. Uma camada canvas desenha o fundo e acompanha redimensionamento e rolagem; a exportação usa uma cópia dessa mesma camada.

A escolha altera somente as cores. Mantém o tamanho dos nós, o layout 3D, a câmera e a topologia. As arestas que herdam as cores dos nós acompanham o mapeamento; uma cor única de arestas permanece independente. As categorias vêm dos valores reais do atributo, sem grupos artificiais nem separação espacial. O agrupamento e a legenda seguem a capacidade da paleta nativa de 18 cores: os grupos mais frequentes recebem cores próprias e os restantes são identificados como “Outros / sem valor”, com aviso quando houver mais de 18 grupos.

Não há login, persistência ou busca semântica nesta etapa. A supersampling fica em 1 e o aviso de alterações não salvas do Helios fica desativado.

## Clusterização pela API

Com a API Python em execução (`npm run dev:backend`), o botão “Clusterizar rede” envia a rede exibida como JSON para `POST /api/networks/cluster`. A resposta é carregada diretamente pelo leitor `HeliosNetwork.fromNodeLinkJSON`, sem salvar uma rede intermediária nem buscar um arquivo pelo path. O resultado substitui a visualização, seleciona `ClusterName` para cores e mostra a legenda dos grupos automaticamente.

O botão funciona com a rede exibida, importada ou recebida de uma pesquisa. Para obter nomes descritivos, os nós devem possuir `title` em inglês; sem títulos, os grupos recebem letras. Essa ação e a busca no OpenAlex mantêm apenas o maior componente conectado fraco, removendo os isolados e componentes menores antes da clusterização. Todos os clusters dentro do componente principal são preservados. Durante o processamento, novos envios são bloqueados. Falhas de conexão, dados inválidos e indisponibilidade do modelo exibem mensagem e permitem tentar novamente ou importar outra rede.

No desenvolvimento, o proxy Vite encaminha `/api` para `http://127.0.0.1:8000`. Na publicação, o servidor deve encaminhar `/api` para o backend na mesma origem. A importação local continua sem enviar dados até o usuário solicitar a clusterização. Falta de resultados, consulta recusada, limite e falhas do OpenAlex são informados na tela, com nova tentativa.

## Exportações

“Exportar Rede” baixa um JSON node-link da rede ativa, tanto para o exemplo oficial quanto para arquivos importados. Usa o escritor nativo `HeliosNetwork.saveNodeLinkJSON`, preservando topologia, direção e atributos de dados. Buffers internos com prefixo `_helios_` são removidos da cópia exportada: eles são reconstruídos pelo renderizador e perderiam seus tipos nativos em JSON. O resultado pode ser importado novamente pelo Vertex. JSON não é um arquivo de sessão: câmera, escala e mapeamento de cores não são restaurados por essa exportação.

“Exportar Imagem” usa `Helios.exportFigureBlob` e compõe a rede sobre uma cópia do fundo ativo no momento do clique. O PNG inclui o fundo espacial ou branco, o enquadramento, as cores, as arestas atuais e a legenda do atributo na plotagem, nas dimensões da visualização e com supersampling 1. O resultado é opaco. Os controles e a lista HTML dentro de “Aparência” não fazem parte da imagem.

Os nomes seguem o nome da fonte ativa com a extensão de saída. Os botões ficam desabilitados durante carregamento, erro ou outra exportação. Há indicação de preparo, solicitação de download e falha com nova tentativa. Trocar a rede enquanto uma exportação está em andamento descarta o resultado antigo. O navegador controla a conclusão e o destino do download; o app não confirma a gravação em disco. As exportações são processadas no navegador.

### Compatibilidade do pacote

- A dependência Git `d3-force-3d` tem um script de preparação incompatível com Windows. O override no `package.json` da raiz usa o arquivo da mesma revisão oficial (`89d234c3de7cd055d8f7c71cee916479d2ee5c65`), evitando a preparação Git e mantendo o código do fornecedor.
- O bundle publicado do Helios contém URLs de workers referentes ao diretório de build original. O alias do Vite compila o código-fonte incluído no pacote para resolver e empacotar os workers corretamente.
- Declarações locais cobrem os métodos usados de `helios-network` e o método público `destroy` ausente nos tipos do renderizador. Os pacotes em `node_modules` não são modificados.

### Verificação

```sh
npm run test --workspace app-frontend
npm run build --workspace app-frontend
```

Os testes usam o gerador e o armazenamento WASM reais para conferir os 10.000 nós, 20.000 arestas e 120 atalhos do exemplo oficial, os rótulos de identificação e a reprodução da topologia depois de descartar a rede. Também cobrem descoberta de atributos, as oito categorias e suas contagens, domínio numérico de `weight`, restauração do índice e limites de mapeamento/legenda para identificadores únicos.

A validação em navegador isolado compara o exemplo oficial e o Vertex, verifica modo 3D, profundidade das posições, tamanho constante dos nós e controles de arestas. Os testes de importação cobrem JSON/XNET/BXNET reais, atributos de grupo, JSON com `edges`, arquivos inválidos e recuperação após falha. Os testes de exportação verificam a reimportação dos três formatos, grupos, atributos numéricos e de arestas, redes direcionadas, nós isolados, arestas paralelas, nomes de download e exclusão dos buffers internos. A validação de interface também confere os downloads reais, a reabertura do JSON exportado, os pixels de fundo/opacidade dos PNGs nos dois modos, a troca de fundo sem recriar o Helios, recuperação após falha de captura e responsividade em 360 px. As capturas de revisão ficam em `.cache/` e não fazem parte do código do app.

O Vite 6 foi selecionado para compatibilidade com o Node 18 disponível neste ambiente.
