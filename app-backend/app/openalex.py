"""Busca em títulos/resumos e construção de uma rede de citações reais."""

from datetime import UTC, datetime, timedelta
from collections.abc import AsyncGenerator
import asyncio
import math

from fastapi import HTTPException
import httpx2 as httpx
from pydantic import BaseModel, ConfigDict, Field

from .networks import NetworkData, NetworkLink, NetworkNode
from .openalex_limits import OpenAlexUsage, OpenAlexWait, limit_reason, record_credits, retry_after_seconds

WORKS_URL = "https://api.openalex.org/works"
SELECT_FIELDS = "id,title,doi,publication_year,cited_by_count,referenced_works,primary_topic"
PAGE_SIZE = 100
MAX_RATE_LIMIT_RETRIES = 5


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    query: str = Field(min_length=1, max_length=500)


class OpenAlexTopic(BaseModel):
    display_name: str | None = None


class OpenAlexWork(BaseModel):
    id: str = Field(pattern=r"^https://openalex\.org/W\d+$")
    title: str | None = None
    doi: str | None = None
    publication_year: int | None = None
    cited_by_count: int = 0
    referenced_works: list[str] = Field(default_factory=list)
    primary_topic: OpenAlexTopic | None = None


class OpenAlexMeta(BaseModel):
    count: int = Field(ge=0)
    next_cursor: str | None


class OpenAlexResponse(BaseModel):
    meta: OpenAlexMeta
    results: list[OpenAlexWork]
    usage: OpenAlexUsage | None = None


async def fetch_work_page(client: httpx.AsyncClient, query: str, cursor: str) -> httpx.Response:
    try:
        response = await client.get(
            WORKS_URL,
            params={
                "search.title_and_abstract": query,
                "per_page": PAGE_SIZE,
                "cursor": cursor,
                "select": SELECT_FIELDS,
            },
        )
        return response
    except httpx.TimeoutException as error:
        raise HTTPException(504, "O OpenAlex demorou a responder. Tente novamente.") from error
    except httpx.RequestError as error:
        raise HTTPException(502, "Não foi possível conectar ao OpenAlex. Tente novamente.") from error


def parse_work_page(response: httpx.Response) -> OpenAlexResponse:
    if response.status_code == 400:
        raise HTTPException(422, "O OpenAlex recusou a consulta. Confira os operadores, as aspas e os parênteses.")
    if response.status_code in (401, 403):
        raise HTTPException(503, "O OpenAlex recusou o acesso. Verifique OPENALEX_API_KEY no backend.")
    if not response.is_success:
        raise HTTPException(502, "O OpenAlex está indisponível. Tente novamente mais tarde.")
    try:
        return OpenAlexResponse.model_validate(response.json())
    except ValueError as error:
        raise HTTPException(502, "O OpenAlex retornou dados incompatíveis. Tente novamente.") from error


async def iter_work_pages(query: str, api_key: str) -> AsyncGenerator[OpenAlexResponse | OpenAlexWait, None]:
    """Percorre todos os cursores; PAGE_SIZE é o lote da API, não um limite total."""
    cursor: str | None = "*"
    seen_cursors: set[str] = set()
    usage = OpenAlexUsage()
    retries = 0
    async with httpx.AsyncClient(
        headers={"User-Agent": "Vertex/0.1", "Authorization": f"Bearer {api_key}"},
        timeout=30,
    ) as client:
        while cursor is not None:
            if not cursor or cursor in seen_cursors:
                raise HTTPException(502, "O OpenAlex repetiu um cursor. A coleta foi interrompida sem gerar uma rede parcial.")
            usage.requests += 1
            try:
                response = await fetch_work_page(client, query, cursor)
            except HTTPException as error:
                usage.credits_complete = False
                raise HTTPException(error.status_code, {"message": str(error.detail), "usage": usage.model_dump()}) from error
            record_credits(usage, response)
            if response.status_code == 429:
                reason = limit_reason(response)
                if reason == "daily_budget":
                    raise HTTPException(429, {"kind": reason, "message": "A franquia diária do OpenAlex foi esgotada. Aguarde a renovação antes de iniciar outra coleta.", "usage": usage.model_dump()})
                if reason == "unknown":
                    raise HTTPException(429, {"kind": "unknown_rate_limit", "message": "O OpenAlex bloqueou a consulta sem informar um intervalo de retomada. Consulte o uso da conta antes de tentar novamente.", "usage": usage.model_dump()})
                if retries >= MAX_RATE_LIMIT_RETRIES:
                    raise HTTPException(429, {"kind": "retry_exhausted", "message": "O OpenAlex manteve o bloqueio após as tentativas de retomada. A coleta foi interrompida sem apresentar uma rede parcial.", "usage": usage.model_dump()})
                now = datetime.now(UTC)
                fallback = 300 if reason == "new_account" else min(60, 5 * 2**retries)
                delay = retry_after_seconds(response.headers.get("Retry-After"), now) or fallback
                retry_at = (now + timedelta(seconds=delay)).isoformat()
                remaining = delay
                while remaining > 0:
                    yield OpenAlexWait(reason=reason, retry_at=retry_at, retry_after=math.ceil(remaining), usage=usage.model_copy())
                    pause = min(15, remaining)
                    await asyncio.sleep(pause)
                    remaining -= pause
                retries += 1
                continue
            try:
                page = parse_work_page(response)
            except HTTPException as error:
                raise HTTPException(error.status_code, {"message": str(error.detail), "usage": usage.model_dump()}) from error
            if not page.results and page.meta.next_cursor is not None:
                raise HTTPException(502, {"message": "O OpenAlex retornou uma página vazia antes do fim da coleta.", "usage": usage.model_dump()})
            seen_cursors.add(cursor)
            usage.pages += 1
            page.usage = usage.model_copy()
            yield page
            cursor = page.meta.next_cursor
            retries = 0


def build_citation_network(response: OpenAlexResponse, query: str) -> NetworkData:
    # Keep relevance order, removing duplicate IDs without adding outside papers.
    works: dict[str, OpenAlexWork] = {}
    for work in response.results:
        works.setdefault(work.id, work)
    ordered = list(works.values())
    if not ordered:
        raise HTTPException(404, "Nenhum artigo encontrado em títulos e resumos. Experimente outros termos ou OR.")
    links = []
    seen = set()
    for work in ordered:
        for target in work.referenced_works:
            pair = (work.id, target)
            if target in works and target != work.id and pair not in seen:
                links.append(NetworkLink(source=work.id, target=target))
                seen.add(pair)
    connected = {node_id for link in links for node_id in (link.source, link.target)}
    nodes = [
        NetworkNode.model_validate({
            "id": work.id,
            "title": work.title,
            "label": work.title or work.id.rsplit("/", 1)[-1],
            "doi": work.doi,
            "publication_year": work.publication_year,
            "cited_by_count": work.cited_by_count,
            "topic": work.primary_topic.display_name if work.primary_topic and work.primary_topic.display_name else "Sem tópico",
        })
        for work in ordered
    ]
    return NetworkData(
        directed=True,
        nodes=nodes,
        links=links,
        graph={
            "source": "OpenAlex",
            "query": query,
            "search_scope": "title_and_abstract",
            "relation": "citation",
            "total_results": response.meta.count,
            "collected_papers": len(nodes),
            "collection_complete": True,
            "isolated_papers": len(works.keys() - connected),
            "fetched_at": datetime.now(UTC).isoformat(),
        },
    )
