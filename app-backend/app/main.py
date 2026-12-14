import logging
import json
import os
from importlib.util import find_spec
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Literal, cast

from fastapi import FastAPI, HTTPException, Path, Query
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool

from .analysis import AnalysisRequest, analyze_network
from .collections_api import router as collections_router
from .config import load_environment
from .ml.apply_bardosova import apply_bardosova
from .networks import ClusterRequest, NetworkData, graph_to_network, network_to_graph
from .openalex import (
    OpenAlexMeta, OpenAlexResponse, OpenAlexSuggestion, OpenAlexWork, SearchRequest, WorkDetails, get_work_details,
    build_citation_network, iter_work_pages, suggest_entities,
)
from .openalex_limits import OpenAlexUsage, OpenAlexWait
from .similarity import MAX_SIMILARITY_PAPERS, build_similarity_network

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    load_environment()
    yield


app = FastAPI(
    title="Vertex API",
    version="0.1.0",
    description="API para busca de papers no OpenAlex e geração de redes com machine learning.",
    lifespan=lifespan,
)


app.include_router(collections_router)

@app.get("/health", tags=["Sistema"])
def health() -> dict[str, str]:
    return {"status": "ok", "service": "app-backend"}


@app.post("/api/networks/cluster", tags=["Redes"], response_model=NetworkData, response_model_exclude_none=True)
def cluster_network(request: ClusterRequest) -> NetworkData:
    """Recebe uma rede e devolve nós, arestas e comunidades, sem salvar arquivos."""
    try:
        graph = network_to_graph(request.network)
        graph.delete_vertices([index for index, degree in enumerate(graph.degree(mode="all")) if degree == 0])
        if graph.vcount() == 0:
            raise HTTPException(422, "A rede não possui nós conectados por arestas. Nenhuma rede foi gerada.")
        result = apply_bardosova(
            graph, weights=request.weights,
            use_major_component=request.use_major_component, markov_time=request.markov_time,
        )
    except (TypeError, ValueError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except RuntimeError as error:
        logger.exception("Falha ao clusterizar a rede.")
        raise HTTPException(
            status_code=503,
            detail="O modelo está indisponível. Verifique os recursos NLTK no backend.",
        ) from error
    result["markov_time"] = request.markov_time
    return graph_to_network(result)


def progress_event(
    stage: str, completed: int | None = None, total: int | None = None,
    *, usage: OpenAlexUsage | None = None, wait: OpenAlexWait | None = None,
) -> str:
    event: dict[str, object] = {"type": "progress", "stage": stage, "completed": completed, "total": total}
    if usage is not None:
        event["usage"] = usage.model_dump()
    if wait is not None:
        event.update(reason=wait.reason, retry_at=wait.retry_at, retry_after=wait.retry_after)
    return json.dumps(event) + "\n"


async def search_events(search: SearchRequest, api_key: str) -> AsyncIterator[str]:
    works: dict[str, OpenAlexWork] = {}
    expected = 0
    source_work_count = 0
    usage = OpenAlexUsage()
    try:
        if search.cited_author_id or search.cited_author_ids:
            yield progress_event("collecting_author", 0)
            source_works: dict[str, OpenAlexWork] = {}
            source_expected = 0
            cited_authors = search.cited_author_ids or ([search.cited_author_id] if search.cited_author_id else [])
            author_search = SearchRequest(author_ids=cited_authors)
            async for page in iter_work_pages(author_search, api_key, usage=usage):
                if isinstance(page, OpenAlexWait):
                    yield progress_event("waiting", len(source_works), source_expected or None, usage=usage, wait=page)
                    continue
                source_expected = max(source_expected, page.meta.count)
                for work in page.results:
                    source_works.setdefault(work.id, work)
                yield progress_event("collecting_author", len(source_works), max(source_expected, len(source_works)), usage=usage)
            if len(source_works) < source_expected:
                raise HTTPException(502, "A coleta dos trabalhos do pesquisador ficou incompleta. Nenhuma rede parcial foi gerada.")
            if not source_works:
                raise HTTPException(404, "Nenhum trabalho do pesquisador foi encontrado no OpenAlex.")
            source_work_count = len(source_works)
            source_ids = [work_id.rsplit("/", 1)[-1] for work_id in source_works]
            citing_search = search.model_copy(update={"cited_author_id": None, "cited_author_ids": None})
            yield progress_event("collecting_citers", 0, usage=usage)
            for offset in range(0, len(source_ids), 100):
                batch_ids = source_ids[offset:offset + 100]
                batch_results: set[str] = set()
                batch_expected = 0
                async for page in iter_work_pages(citing_search, api_key, cited_work_ids=batch_ids, usage=usage):
                    if isinstance(page, OpenAlexWait):
                        yield progress_event("waiting", len(works), None, usage=usage, wait=page)
                        continue
                    batch_expected = max(batch_expected, page.meta.count)
                    for work in page.results:
                        batch_results.add(work.id)
                        works.setdefault(work.id, work)
                    if search.network_type == "similarity" and len(works) > MAX_SIMILARITY_PAPERS:
                        raise HTTPException(422, f"Mais de {MAX_SIMILARITY_PAPERS} artigos citantes encontrados. Restrinja a busca por ano ou tópico para gerar a rede de similaridade.")
                    yield progress_event("collecting_citers", len(works), None, usage=usage)
                if len(batch_results) < batch_expected:
                    raise HTTPException(502, "A coleta dos artigos citantes ficou incompleta. Nenhuma rede parcial foi gerada.")
            expected = len(works)
        else:
            yield progress_event("collecting", 0)
            async for page in iter_work_pages(search, api_key):
                if isinstance(page, OpenAlexWait):
                    usage = page.usage
                    yield progress_event("waiting", len(works), expected or None, usage=usage, wait=page)
                    continue
                if page.usage is not None:
                    usage = page.usage
                expected = max(expected, page.meta.count)
                if search.network_type == "similarity" and expected > MAX_SIMILARITY_PAPERS:
                    raise HTTPException(422, f"A rede de similaridade aceita até {MAX_SIMILARITY_PAPERS} artigos. Restrinja a busca com filtros.")
                for work in page.results:
                    works.setdefault(work.id, work)
                yield progress_event("collecting", len(works), max(expected, len(works)), usage=usage)
            if len(works) < expected:
                raise HTTPException(502, f"Coleta incompleta: {len(works)} de {expected} artigos. Nenhuma rede parcial foi gerada; tente novamente.")
        yield progress_event("building", usage=usage)
        papers = OpenAlexResponse(meta=OpenAlexMeta(count=len(works), next_cursor=None), results=list(works.values()))
        builder = build_similarity_network if search.network_type == "similarity" else build_citation_network
        network = await run_in_threadpool(builder, papers, search)
        if search.network_type == "similarity" and not network.links:
            raise HTTPException(422, "Nenhuma conexão de similaridade foi encontrada. Tente outra consulta ou outros filtros; os artigos precisam ter resumo.")
        if search.cited_author_id or search.cited_author_ids:
            network.graph["cited_author_work_count"] = source_work_count
        works.clear()
        del papers
        yield progress_event("clustering", usage=usage)
        result = await run_in_threadpool(cluster_network, ClusterRequest(network=network, weights="weight" if search.network_type == "similarity" else None, markov_time=search.markov_time))
        result.graph["plotted_papers"] = len(result.nodes)
        result.graph["disconnected_papers"] = len(network.nodes) - cast(int, network.graph["isolated_papers"]) - len(result.nodes)
        result.graph["cluster_count"] = len({node.model_extra["ClusterIndex"] for node in result.nodes if node.model_extra})
        result.graph["openalex_usage"] = usage.model_dump()
        yield progress_event("transferring", usage=usage)
        # Helios cannot infer an attribute schema when its first value is null.
        # Missing optional bibliographic fields are represented by absent keys.
        payload = await run_in_threadpool(result.model_dump_json, exclude_none=True)
        yield '{"type":"network","network":'
        yield payload
        yield '}\n'
    except HTTPException as error:
        detail = error.detail if isinstance(error.detail, dict) else {"message": str(error.detail)}
        yield json.dumps({"type": "error", "status": error.status_code, "usage": usage.model_dump(), **detail}, ensure_ascii=False) + "\n"
    except Exception:
        logger.exception("Falha durante a geração completa da rede.")
        yield json.dumps({"type": "error", "status": 500, "message": "Não foi possível concluir a geração da rede. Nenhum resultado parcial foi apresentado."}, ensure_ascii=False) + "\n"


@app.post("/api/networks/search", tags=["Redes"], response_class=StreamingResponse)
async def search_network(request: SearchRequest) -> StreamingResponse:
    """Transmite progresso e, ao concluir todos os cursores, a rede completa em NDJSON."""
    api_key = os.getenv("OPENALEX_API_KEY", "").strip()
    if not api_key:
        raise HTTPException(503, "Configure OPENALEX_API_KEY no backend para coletar todos os artigos. O OpenAlex exige uma chave para paginar além da primeira página.")
    if request.network_type == "similarity" and request.similarity_method == "specter" and find_spec("sentence_transformers") is None:
        raise HTTPException(503, "SPECTER não está instalado. Habilite a opção semântica no backend antes de iniciar a busca.")
    return StreamingResponse(
        search_events(request, api_key),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


@app.get("/api/networks/search/suggestions/{entity}", tags=["Redes"])
async def search_suggestions(
    entity: Literal["authors", "institutions"],
    q: Annotated[str, Query(min_length=2, max_length=200)],
) -> list[OpenAlexSuggestion]:
    query = q.strip()
    if len(query) < 2:
        raise HTTPException(422, "Digite pelo menos dois caracteres para buscar sugestões.")
    api_key = os.getenv("OPENALEX_API_KEY", "").strip()
    if not api_key:
        raise HTTPException(503, "Configure OPENALEX_API_KEY no backend para buscar sugestões no OpenAlex.")
    return await suggest_entities(entity, query, api_key)


@app.get("/api/works/{work_id}", tags=["Artigos"], response_model=WorkDetails)
async def work_details(work_id: Annotated[str, Path(pattern=r"^W[0-9]+$", max_length=32)]) -> WorkDetails:
    api_key = os.getenv("OPENALEX_API_KEY", "").strip()
    if not api_key:
        raise HTTPException(503, "Configure OPENALEX_API_KEY no backend para consultar o artigo.")
    return await get_work_details(work_id, api_key)


@app.post("/api/networks/analyze", tags=["Redes"])
def analyze(request: AnalysisRequest) -> dict:
    try:
        return analyze_network(request)
    except (ValueError, TypeError) as error:
        raise HTTPException(422, str(error)) from error
