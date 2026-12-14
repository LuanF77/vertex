"""Busca de artigos no OpenAlex e construção de uma rede de citações reais."""

from datetime import UTC, datetime, timedelta
from collections.abc import AsyncGenerator
import asyncio
import math
import re
from typing import Annotated, Literal, Self

from fastapi import HTTPException
import httpx2 as httpx
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator, model_validator

from .abstracts import abstract_text
from .networks import NetworkData, NetworkLink, NetworkNode
from .openalex_limits import OpenAlexUsage, OpenAlexWait, limit_reason, record_credits, retry_after_seconds

OPENALEX_URL = "https://api.openalex.org"
SELECT_FIELDS = "id,title,doi,publication_year,cited_by_count,referenced_works,primary_topic,authorships,abstract_inverted_index"
PAGE_SIZE = 100
MAX_RATE_LIMIT_RETRIES = 5
MAX_FILTER_VALUES = 100

AuthorId = Annotated[str, Field(pattern=r"^(?:https://openalex\.org/)?A[0-9]+$", max_length=64)]
InstitutionId = Annotated[str, Field(pattern=r"^(?:https://openalex\.org/)?I[0-9]+$", max_length=64)]
CountryCode = Annotated[str, Field(pattern=r"^[A-Za-z]{2}$"), AfterValidator(str.upper)]


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    query: str | None = Field(default=None, min_length=1, max_length=500)
    author_id: AuthorId | None = None
    cited_author_id: AuthorId | None = None
    cited_author_ids: list[AuthorId] | None = Field(default=None, min_length=1, max_length=MAX_FILTER_VALUES)
    institution_id: InstitutionId | None = None
    country_code: CountryCode | None = None
    author_ids: list[AuthorId] | None = Field(default=None, min_length=1, max_length=MAX_FILTER_VALUES)
    institution_ids: list[InstitutionId] | None = Field(default=None, min_length=1, max_length=MAX_FILTER_VALUES)
    country_codes: list[CountryCode] | None = Field(default=None, min_length=1, max_length=MAX_FILTER_VALUES)
    address: str | None = Field(default=None, min_length=1, max_length=500)
    network_type: Literal["citation", "similarity"] = "citation"
    similarity_method: Literal["tfidf", "specter"] = "tfidf"
    markov_time: float = Field(default=1.0, ge=0.01, le=100, allow_inf_nan=False, strict=True)
    year_from: int | None = Field(default=None, ge=1800, le=2100)
    year_to: int | None = Field(default=None, ge=1800, le=2100)

    @field_validator("address")
    @classmethod
    def validate_address(cls, value: str | None) -> str | None:
        # O OpenAlex interpreta uma chave depois de uma vírgula como outro filtro.
        if value is not None and re.search(r",\s*[\w.]+\s*:", value):
            raise ValueError("O endereço deve conter apenas a consulta de afiliação.")
        return value

    @model_validator(mode="after")
    def validate_criteria(self) -> Self:
        for singular, plural in ((self.author_id, self.author_ids), (self.cited_author_id, self.cited_author_ids), (self.institution_id, self.institution_ids), (self.country_code, self.country_codes)):
            if singular and plural:
                raise ValueError("Envie um valor ou uma lista para cada filtro.")
        if self.year_from and self.year_to and self.year_from > self.year_to:
            raise ValueError("O ano inicial deve ser anterior ou igual ao ano final.")
        if not self.model_dump(exclude_none=True, exclude={"network_type", "year_from", "year_to", "markov_time", "similarity_method"}):
            raise ValueError("Preencha pelo menos um critério de busca.")
        return self


class OpenAlexSuggestion(BaseModel):
    id: str = Field(pattern=r"^https://openalex\.org/[AI][0-9]+$")
    display_name: str
    hint: str | None = None


class OpenAlexSuggestions(BaseModel):
    results: list[OpenAlexSuggestion]


class OpenAlexTopic(BaseModel):
    display_name: str | None = None


class OpenAlexNamedEntity(BaseModel):
    display_name: str | None = None


class OpenAlexAuthorship(BaseModel):
    author: OpenAlexNamedEntity | None = None
    institutions: list[OpenAlexNamedEntity] = Field(default_factory=list)


class OpenAlexWork(BaseModel):
    id: str = Field(pattern=r"^https://openalex\.org/W\d+$")
    title: str | None = None
    doi: str | None = None
    publication_year: int | None = None
    cited_by_count: int = 0
    referenced_works: list[str] = Field(default_factory=list)
    primary_topic: OpenAlexTopic | None = None
    abstract_inverted_index: dict[str, list[int]] | None = None
    authorships: list[OpenAlexAuthorship] = Field(default_factory=list)


class OpenAlexLocation(BaseModel):
    landing_page_url: str | None = None


class WorkDetails(BaseModel):
    title: str | None = None
    doi: str | None = None
    abstract: str | None = None
    landing_page_url: str | None = None


async def get_work_details(work_id: str, api_key: str) -> WorkDetails:
    async with openalex_client(api_key) as client:
        response = await fetch_openalex(client, f"works/{work_id}", {"select": "id,title,doi,abstract_inverted_index,primary_location"})
    if response.status_code == 404:
        raise HTTPException(404, "Artigo não encontrado no OpenAlex.")
    if response.status_code == 429:
        raise HTTPException(429, "O OpenAlex limitou as consultas. Tente novamente mais tarde.")
    check_openalex_response(response)
    try:
        data = response.json()
        work = OpenAlexWork.model_validate(data)
        location = OpenAlexLocation.model_validate(data["primary_location"]) if data.get("primary_location") else None
    except (ValueError, TypeError) as error:
        raise HTTPException(502, "O OpenAlex retornou dados incompatíveis para o artigo.") from error
    return WorkDetails(title=work.title, doi=work.doi, abstract=abstract_text(work.abstract_inverted_index) or None,
                       landing_page_url=location.landing_page_url if location else None)


class OpenAlexMeta(BaseModel):
    count: int = Field(ge=0)
    next_cursor: str | None


class OpenAlexResponse(BaseModel):
    meta: OpenAlexMeta
    results: list[OpenAlexWork]
    usage: OpenAlexUsage | None = None


def openalex_client(api_key: str) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        headers={"User-Agent": "Vertex/0.1", "Authorization": f"Bearer {api_key}"},
        timeout=30,
    )


async def fetch_openalex(client: httpx.AsyncClient, path: str, params: dict[str, str | int]) -> httpx.Response:
    try:
        return await client.get(f"{OPENALEX_URL}/{path}", params=params)
    except httpx.TimeoutException as error:
        raise HTTPException(504, "O OpenAlex demorou a responder. Tente novamente.") from error
    except httpx.RequestError as error:
        raise HTTPException(502, "Não foi possível conectar ao OpenAlex. Tente novamente.") from error


def check_openalex_response(response: httpx.Response) -> None:
    if response.status_code == 400:
        raise HTTPException(422, "O OpenAlex recusou a consulta. Confira os operadores, as aspas e os parênteses.")
    if response.status_code in (401, 403):
        raise HTTPException(503, "O OpenAlex recusou o acesso. Verifique OPENALEX_API_KEY no backend.")
    if not response.is_success:
        raise HTTPException(502, "O OpenAlex está indisponível. Tente novamente mais tarde.")


async def suggest_entities(entity: Literal["authors", "institutions"], query: str, api_key: str) -> list[OpenAlexSuggestion]:
    if entity == "authors" and re.fullmatch(r"[0-9]{4}-[0-9]{4}-[0-9]{4}-[0-9]{3}[0-9Xx]", query):
        query = f"https://orcid.org/{query.upper()}"
    async with openalex_client(api_key) as client:
        response = await fetch_openalex(client, f"autocomplete/{entity}", {"q": query})
    if response.status_code == 429:
        raise HTTPException(429, "O OpenAlex limitou as consultas de sugestões. Tente novamente mais tarde.")
    check_openalex_response(response)
    try:
        suggestions = OpenAlexSuggestions.model_validate(response.json())
    except ValueError as error:
        raise HTTPException(502, "O OpenAlex retornou sugestões incompatíveis. Tente novamente.") from error
    prefix = "A" if entity == "authors" else "I"
    return [suggestion for suggestion in suggestions.results if suggestion.id.rsplit("/", 1)[-1].startswith(prefix)]


def parse_work_page(response: httpx.Response) -> OpenAlexResponse:
    check_openalex_response(response)
    try:
        return OpenAlexResponse.model_validate(response.json())
    except ValueError as error:
        raise HTTPException(502, "O OpenAlex retornou dados incompatíveis. Tente novamente.") from error


async def iter_work_pages(
    search: SearchRequest, api_key: str, *, start: str = "*", abstracts: bool = False,
    cited_work_ids: list[str] | None = None, usage: OpenAlexUsage | None = None,
) -> AsyncGenerator[OpenAlexResponse | OpenAlexWait, None]:
    """Percorre todos os cursores; PAGE_SIZE é o lote da API, não um limite total."""
    if search.cited_author_id or search.cited_author_ids:
        raise ValueError("A busca de citantes exige coletar os trabalhos do pesquisador antes de consultar as citações.")
    cursor: str | None = start
    seen_cursors: set[str] = set()
    if usage is None:
        usage = OpenAlexUsage()
    retries = 0
    params: dict[str, str | int] = {"per_page": PAGE_SIZE, "select": SELECT_FIELDS}

    if search.query:
        params["search.title_and_abstract"] = search.query
    filters = []
    for key, singular, plural in (
        ("authorships.author.id", search.author_id, search.author_ids),
        ("authorships.institutions.id", search.institution_id, search.institution_ids),
        ("authorships.countries", search.country_code, search.country_codes),
    ):
        values = plural or ([singular] if singular else [])
        if values:
            unique_values = dict.fromkeys(value.removeprefix("https://openalex.org/") for value in values)
            filters.append(f"{key}:{'|'.join(unique_values)}")
    if search.year_from:
        filters.append(f"from_publication_date:{search.year_from}-01-01")
    if search.year_to:
        filters.append(f"to_publication_date:{search.year_to}-12-31")
    if cited_work_ids is not None:
        if not 1 <= len(cited_work_ids) <= 100 or any(not re.fullmatch(r"W[0-9]+", value) for value in cited_work_ids):
            raise ValueError("Lote de trabalhos citados inválido.")
        filters.append(f"cites:{'|'.join(cited_work_ids)}")
    if search.address:
        filters.append(f"raw_affiliation_strings.search:{search.address}")
    if filters:
        params["filter"] = ",".join(filters)

    async with openalex_client(api_key) as client:
        while cursor is not None:
            if not cursor or cursor in seen_cursors:
                raise HTTPException(502, "O OpenAlex repetiu um cursor. A coleta foi interrompida sem gerar uma rede parcial.")
            usage.requests += 1
            try:
                response = await fetch_openalex(client, "works", {**params, "cursor": cursor})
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


def build_citation_network(response: OpenAlexResponse, search: SearchRequest) -> NetworkData:
    # Keep relevance order, removing duplicate IDs without adding outside papers.
    works: dict[str, OpenAlexWork] = {}
    for work in response.results:
        works.setdefault(work.id, work)
    ordered = list(works.values())
    if not ordered:
        raise HTTPException(404, "Nenhum artigo corresponde aos critérios de busca. Ajuste os termos ou filtros.")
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
            "abstract": abstract_text(work.abstract_inverted_index) or None,
            "publication_year": work.publication_year,
            "cited_by_count": work.cited_by_count,
            "authors": "; ".join(dict.fromkeys(a.author.display_name for a in work.authorships if a.author and a.author.display_name)) or None,
            "institutions": "; ".join(dict.fromkeys(i.display_name for a in work.authorships for i in a.institutions if i.display_name)) or None,
            "topic": work.primary_topic.display_name if work.primary_topic and work.primary_topic.display_name else "Sem tópico",
        })
        for work in ordered
    ]
    search_metadata = search.model_dump(mode="json", exclude_none=True, exclude={"query", "network_type", "markov_time", "similarity_method"})
    return NetworkData(
        directed=True,
        nodes=nodes,
        links=links,
        graph={
            "source": "OpenAlex",
            **({"query": search.query} if search.query is not None else {}),
            "search_scope": "citing_author" if search.cited_author_id or search.cited_author_ids else "title_and_abstract" if search.query else "authorships",
            **({"search_filters": search_metadata} if search_metadata else {}),
            "relation": "citation",
            "total_results": response.meta.count,
            "collected_papers": len(nodes),
            "collection_complete": True,
            "isolated_papers": len(works.keys() - connected),
            "fetched_at": datetime.now(UTC).isoformat(),
        },
    )
