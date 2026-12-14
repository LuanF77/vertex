# Instalar o Vertex

Este pacote inicia o frontend e o backend usando imagens prontas do GitHub Container Registry. Não é necessário ter o código-fonte, Python, Node ou uv.

## Requisitos

- Windows ou Linux com processador Intel/AMD de 64 bits.
- Docker Engine e Docker Compose v2. No Windows, use Docker Desktop com contêineres Linux e WSL 2.
- Internet para baixar as imagens e pesquisar no OpenAlex.

## Primeira instalação

Coloque `docker-compose.yaml`, `.env.example` e este README na mesma pasta. Copie `.env.example` para `.env` usando o explorador de arquivos. No `.env`, configure:

- `VERTEX_REGISTRY_IMAGE`: prefixo publicado, já preenchido como `ghcr.io/seu-usuario/seu-repositorio`.
- `VERTEX_VERSION`: versão publicada; inicialmente `0.1.0`.
- `OPENALEX_API_KEY`: chave da conta que fará as consultas. Preencha-a apenas neste computador e não compartilhe o arquivo.
- `VERTEX_PORT`: porta local, inicialmente `8080`.

Se as imagens forem privadas, o usuário do GitHub precisa ter permissão de leitura dos pacotes. Crie um personal access token **classic** com `read:packages`, autorize-o para SSO se a organização exigir e execute:

```sh
docker login ghcr.io -u SEU_USUARIO_GITHUB
```

Informe o token no campo de senha solicitado pelo Docker. Não use a senha normal do GitHub nem inclua o token no `.env` do Vertex. Para imagens públicas, o login não é necessário. O token do registry e a chave do OpenAlex têm finalidades diferentes.

Abra um terminal nessa pasta e execute:

```sh
docker compose pull
docker compose up -d --wait
docker compose ps
```

Acesse **http://localhost:8080**, ou a porta configurada. O app atende somente neste computador. O backend fica na rede interna dos contêineres. HTTPS e acesso pela internet não são necessários para esta instalação local.

O backend já inclui o modelo e os recursos NLTK. Sem a chave do OpenAlex, é possível abrir a interface e importar arquivos; a pesquisa avisa que falta configurar a chave. A capacidade das consultas depende da memória disponível no Docker e da franquia da conta OpenAlex. O app continua coletando todos os artigos da consulta.

## Atualizar

Altere `VERTEX_VERSION` no `.env` para a versão publicada e execute novamente:

```sh
docker compose pull
docker compose up -d --wait
```

Para voltar à versão anterior, restaure o valor de `VERTEX_VERSION` e repita esses comandos. Depois de alterar apenas a chave, use `docker compose up -d --force-recreate backend`.

## Parar e diagnosticar

```sh
docker compose logs --tail=100
docker compose stop
docker compose start
docker compose down
```

`down` remove os contêineres. As redes são processadas em memória: exporte os resultados desejados pela interface antes de encerrar. Se a porta estiver ocupada, altere `VERTEX_PORT` e execute `docker compose up -d`.
