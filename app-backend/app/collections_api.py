"""Uma fila local independente da conexão HTTP. Executar com um worker Uvicorn."""

import asyncio
import hashlib
import json
import logging
import math
import os
import shutil
import sqlite3
import tempfile
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal, Any, cast

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask

from .block_similarity import similarity_graph
from .exports import export, records
from .networks import NetworkData, graph_to_network, network_to_graph
from .openalex import (
    PAGE_SIZE,
    OpenAlexWait,
    SearchRequest,
    check_openalex_response,
    fetch_openalex,
    iter_work_pages,
    openalex_client,
)
from .research import Settings, analyze, build, fingerprint, labels, resumable, tokenize

router = APIRouter(prefix="/api")
pool = ThreadPoolExecutor(max_workers=1)
lock = threading.RLock()
active = {}


def home(x_vertex_session: Annotated[str, Header(pattern=r"^[a-f0-9]{64}$")]):
    path = (
        Path(os.getenv("VH_DATA", "collections"))
        / hashlib.sha256(x_vertex_session.encode()).hexdigest()
    )
    path.mkdir(parents=True, exist_ok=True)
    return path


Root = Annotated[Path, Depends(home)]
Key = Annotated[str | None, Header(alias="X-OpenAlex-Key")]


def key(k):
    value = (k or os.getenv("OPENALEX_API_KEY", "")).strip()
    if len(value) > 512 or not value.isascii() or any(ord(ch) < 33 for ch in value):
        raise HTTPException(422, "Formato de chave inválido.")
    if not value:
        raise HTTPException(
            503, "Configure OPENALEX_API_KEY ou informe uma chave temporária."
        )
    return value


def put(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf8")
    tmp.replace(path)


def get(d):
    if not (d / "state.json").is_file():
        raise HTTPException(404, "Coleta inexistente.")
    return json.loads((d / "state.json").read_text(encoding="utf8"))


def status(d):
    with lock:
        state = get(d)
        if d not in active and state["status"] in ("running", "queued"):
            state["status"] = "paused"
            state["stage"] = "Interrompida • retome a coleta"
        return state


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


async def acquire(d, state, api, update, stop):
    manifest = d / "checkpoint.json"
    try:
        entries = json.loads(manifest.read_text()) if manifest.exists() else []
    except json.JSONDecodeError:
        entries = []
    if not isinstance(entries, list):
        entries = []

    cursor = "*"
    valid = []
    seen = set()
    count = 0
    for i, e in enumerate(entries):
        p = d / f"{i:07}.jsonl"
        if (
            not isinstance(e, dict)
            or not {"sha", "start", "next", "total", "n"} <= e.keys()
            or not p.exists()
            or digest(p) != e["sha"]
            or e["start"] != cursor
            or cursor is None
        ):
            break
        valid.append(e)
        seen.add(cursor)
        cursor = e["next"]
        count += e["n"]
    if len(valid) != len(entries):
        put(manifest, valid)
    update(stage="Coleta", collected=count, pages=len(valid))
    if cursor is None:
        update(total=valid[-1]["total"])
        return
    async for page in iter_work_pages(
        SearchRequest(**state["search"]), key(api), start=cursor, abstracts=True
    ):
        if stop.is_set():
            raise InterruptedError
        if isinstance(page, OpenAlexWait):
            update(
                stage=f"Aguardando {page.retry_after}s", usage=page.usage.model_dump()
            )
            continue
        nxt = page.meta.next_cursor
        if nxt in seen or nxt == cursor:
            raise ValueError("Cursor repetido.")
        p = d / f"{len(valid):07}.jsonl"
        tmp = p.with_suffix(".part")
        with tmp.open("w", encoding="utf8") as f:
            for w in page.results:
                f.write(w.model_dump_json() + "\n")
        tmp.replace(p)
        count += len(page.results)
        valid.append(
            dict(
                sha=digest(p),
                n=len(page.results),
                total=page.meta.count,
                start=cursor,
                next=nxt,
            )
        )
        put(manifest, valid)
        seen.add(cursor)
        cursor = nxt
        update(
            stage="Coleta",
            pages=len(valid),
            total=page.meta.count,
            collected=count,
            usage=page.usage.model_dump() if page.usage else None,
        )
        if stop.is_set():
            raise InterruptedError


def worker(d, api, event):
    state = get(d)

    def update(**changes):
        state.update(changes)
        put(d / "state.json", state)
        if event.is_set():
            raise InterruptedError

    try:
        update(status="running", stage="Verificação", error="", processed=0)
        s = Settings(**state["settings"])
        asyncio.run(acquire(d, state, api, update, event))
        entries = json.loads((d / "checkpoint.json").read_text())
        files = [d / f"{i:07}.jsonl" for i in range(len(entries))]
        if not state["collected"]:
            raise ValueError("A consulta não retornou trabalhos.")
        result = d / "analysis.sqlite"
        signature = (
            fingerprint(s)
            + digest(d / "checkpoint.json")
            + str(state.get("subset", ""))
        )
        if result.exists() and state.get("signature") == signature:
            update(stage="Atualizando palavras-chave")
        else:
            update(stage="Construção da rede")
            tmp = d / "new.sqlite"
            with closing(sqlite3.connect(tmp)) as db:
                resume = resumable(db, signature)
            if not resume:
                tmp.unlink(missing_ok=True)
            with closing(sqlite3.connect(tmp)) as db:
                if resume:
                    tokenize(db, s, update)
                else:
                    search = state["search"]
                    similar = search["network_type"] == "similarity"
                    g = build(db, files, similar)
                    if similar:
                        g = similarity_graph(
                            db,
                            d,
                            digest(d / "checkpoint.json"),
                            search["similarity_method"],
                            s,
                            update,
                        )
                    assert g is not None
                    update(relation=search["network_type"])
                    if g.vcount() < state["total"]:
                        raise ValueError(
                            "Faltam IDs únicos. Inicie uma nova coleta para atualizar o corpus."
                        )
                    update(
                        unique=g.vcount(),
                        edges=g.ecount(),
                        isolates=g.degree().count(0),
                    )
                    if state.get("subset"):
                        allowed = set(json.loads((d / "subset.json").read_text()))
                        g = g.induced_subgraph(
                            [v.index for v in g.vs if v["id"] in allowed]
                        )
                    analyze(
                        db,
                        g,
                        s,
                        update,
                        weights="weight" if similar else None,
                        signature=signature,
                    )
                db.execute("CREATE TABLE metadata(data TEXT)")
                db.execute(
                    "INSERT INTO metadata VALUES(?)",
                    (
                        json.dumps(
                            dict(
                                search=state["search"],
                                settings=s.model_dump(exclude={"keywords"}),
                            )
                        ),
                    ),
                )
                db.commit()
            update(signature="")
            tmp.replace(result)
        with closing(sqlite3.connect(result)) as db:
            clusters = labels(db, s.keywords)
            put(d / "labels.json", clusters)
            update(
                status="ready",
                stage="Concluída",
                clusters=len(clusters),
                signature=signature,
            )
    except Exception as exc:
        if isinstance(exc, InterruptedError):
            msg = "Pausada pelo usuário."
        elif isinstance(exc, HTTPException):
            msg = (
                exc.detail.get("message")
                if isinstance(exc.detail, dict)
                else exc.detail
            )
        elif isinstance(exc, ValueError):
            msg = str(exc)[:180]
        else:
            logging.error("Análise interrompida (%s)", type(exc).__name__)
            msg = "Falha no processamento. Verifique o disco e os recursos do NLTK."
        if (
            isinstance(exc, HTTPException)
            and isinstance(exc.detail, dict)
            and "usage" in exc.detail
        ):
            state["usage"] = cast(dict[str, Any], exc.detail)["usage"]
        state.update(status="paused", stage="Interrompida", error=msg)
        put(d / "state.json", state)
    finally:
        with lock:
            active.pop(d, None)


def submit(d, state, s, api):
    with lock:
        if d in active:
            raise HTTPException(409, "A coleta já está em execução.")
        # Apply the same policy to new, resumed and derived collections.
        s = s.model_copy(update=dict(
            component="giant", storage="auto", trials=100, ngrams=3,
            clean=True, stop=True, lemma=True,
        ))
        if state["search"]["network_type"] == "similarity":
            s = s.model_copy(update={"flow": "undirected"})
        state["markov_time"] = s.markov
        state.update(
            status="queued", stage="Na fila", settings=s.model_dump(), error=""
        )
        put(d / "state.json", state)
        active[d] = threading.Event()
        pool.submit(worker, d, api, active[d])
        return state


def personal_key(k: str | None) -> str:
    if not k or not k.strip():
        raise HTTPException(403, "Informe uma chave pessoal da OpenAlex.")
    return key(k.strip())


@router.get("/openalex/usage")
async def usage(k: Key = None):
    async with openalex_client(personal_key(k)) as client:
        res = await fetch_openalex(client, "rate-limit", {})
        check_openalex_response(res)
        data = res.json()["rate_limit"]
        return {
            name: data.get(name)
            for name in ("daily_budget_usd", "daily_used_usd", "daily_remaining_usd")
        }


@router.post("/collections/estimate")
async def estimate(search: SearchRequest, k: Key = None):
    if search.cited_author_id or search.cited_author_ids:
        raise HTTPException(422, "A coleta persistente de artigos citantes ainda não está disponível; use a busca de citantes na tela principal.")
    async for page in iter_work_pages(search, personal_key(k)):
        if isinstance(page, OpenAlexWait):
            raise HTTPException(429, "Aguarde antes de estimar.")
        pages = math.ceil(page.meta.count / PAGE_SIZE)
        rate = float(
            os.getenv("VH_SEARCH_USD", "0.001")
            if search.query or search.address
            else os.getenv("VH_FILTER_USD", "0.0001")
        )
        return dict(total=page.meta.count, pages=pages, usd=round(pages * rate, 5))


@router.get("/collections")
def history(root: Root):
    with lock:
        return sorted(
            [status(p.parent) for p in root.glob("*/state.json")],
            key=lambda x: x["created"],
            reverse=True,
        )


@router.post("/collections")
def create(root: Root, search: SearchRequest, settings: Settings, k: Key = None):
    if search.cited_author_id or search.cited_author_ids:
        raise HTTPException(422, "A coleta persistente de artigos citantes ainda não está disponível; use a busca de citantes na tela principal.")
    api = key(k)
    if search.network_type == "similarity" and search.similarity_method == "specter":
        from importlib.util import find_spec

        if find_spec("sentence_transformers") is None:
            raise HTTPException(
                503,
                "Ative VERTEX_ENABLE_SEMANTIC=1 e reconstrua o backend antes de coletar com SPECTER.",
            )
    d = root / uuid.uuid4().hex
    d.mkdir()
    return submit(
        d,
        dict(
            id=d.name,
            search=search.model_dump(exclude_none=True),
            created=datetime.now(UTC).isoformat(),
            collected=0,
            total=0,
            pages=0,
        ),
        settings,
        api,
    )


def folder(root: Root, uid: uuid.UUID):
    d = root / uid.hex
    get(d)
    return d


Dir = Annotated[Path, Depends(folder)]


@router.post("/collections/{uid}/run")
def run(
    d: Dir,
    settings: Settings,
    k: Key = None,
    cluster: int | None = None,
    copy: bool = False,
):
    with lock:
        state = get(d)
        if cluster is not None or copy:
            if status(d)["status"] != "ready":
                raise HTTPException(409, "Aguarde a análise.")
            ids = None
            if cluster is not None:
                with closing(sqlite3.connect(d / "analysis.sqlite")) as db:
                    ids = [
                        r[0]
                        for r in db.execute(
                            "SELECT id FROM selected WHERE c=?", (cluster,)
                        )
                    ]
            if ids == []:
                raise HTTPException(404, "Comunidade inexistente.")
            child = d.parent / uuid.uuid4().hex
            child.mkdir()
            for p in [
                d / "checkpoint.json",
                *d.glob("???????.jsonl"),
                *d.glob("edges-*.sqlite"),
                *d.glob("*.npy"),
            ]:
                try:
                    os.link(p, child / p.name)
                except OSError:
                    shutil.copyfile(p, child / p.name)
            if ids is not None:
                put(child / "subset.json", ids)
                state["subset"] = f"{d.name} / {cluster}"
            elif state.get("subset"):
                shutil.copyfile(d / "subset.json", child / "subset.json")
            state.update(
                id=child.name,
                parent=d.name,
                signature="",
                created=datetime.now(UTC).isoformat(),
            )
            d = child
        return submit(d, state, settings, k)


@router.post("/collections/{uid}/pause")
def pause(d: Dir):
    with lock:
        if d in active:
            active[d].set()
    return {"ok": True}


@router.delete("/collections/{uid}")
def delete(d: Dir):
    with lock:
        if d in active:
            raise HTTPException(409, "Pause e aguarde antes de excluir.")
        shutil.rmtree(d)
    return {"ok": True}


@router.get("/collections/{uid}/data")
def data(d: Dir, c: int | None = None, offset: int = Query(0, ge=0)):
    state = status(d)
    if state["status"] != "ready":
        raise HTTPException(409, "Análise em andamento.")
    with closing(sqlite3.connect(d / "analysis.sqlite")) as db:
        groups = json.loads((d / "labels.json").read_text(encoding="utf8"))
        return groups if c is None else list(records(db, groups, c, True, offset, 50))


@router.get("/collections/{uid}/export/{ext}")
def download(
    d: Dir,
    ext: Literal["json", "view", "xlsx", "csv", "txt", "sqlite", "jsonl", "xnet"],
    c: int | None = None,
):
    state = status(d)
    if state["status"] != "ready":
        raise HTTPException(409, "Aguarde a análise.")
    if c is not None and not 0 <= c < state["clusters"]:
        raise HTTPException(404, "Grupo inexistente.")
    if ext == "sqlite":
        return FileResponse(d / "analysis.sqlite", filename=d.name + ".sqlite")
    tmp = d / (uuid.uuid4().hex + "." + ext)
    try:
        if ext == "jsonl":
            with tmp.open("wb") as f:
                for i in range(state["pages"]):
                    page = d / f"{i:07}.jsonl"
                    with page.open("rb") as src:
                        shutil.copyfileobj(src, f)
        else:
            with closing(sqlite3.connect(d / "analysis.sqlite")) as db:
                export(
                    db,
                    tmp,
                    ext,
                    state,
                    c,
                    json.loads((d / "labels.json").read_text(encoding="utf8")),
                )
        return FileResponse(
            tmp,
            filename=d.name + "." + ext,
            background=BackgroundTask(tmp.unlink, missing_ok=True),
        )
    except Exception:
        tmp.unlink(missing_ok=True)
        raise


@router.post("/research/import", response_model_exclude_none=True)
def imported(network: NetworkData, settings: Settings) -> NetworkData:
    """Analisa uma rede do Helios sem incorporar seus atributos ao histórico OpenAlex."""
    try:
        graph = network_to_graph(network)
        with tempfile.TemporaryDirectory() as folder:
            with closing(sqlite3.connect(Path(folder) / "results.sqlite")) as db:
                db.execute(
                    "CREATE TABLE papers(id TEXT PRIMARY KEY,title,abstract,doi,year,citations,topic)"
                )
                db.executemany(
                    "INSERT INTO papers VALUES(?,?,?,NULL,NULL,NULL,NULL)",
                    (
                        (
                            str(node.id),
                            node.title or str(getattr(node, "label", "") or ""),
                            str(getattr(node, "abstract", "") or ""),
                        )
                        for node in network.nodes
                    ),
                )
                graph = analyze(
                    db,
                    graph,
                    settings,
                    lambda **kwargs: None,
                    weights="weight"
                    if "weight" in graph.es.attribute_names()
                    else None,
                )
                names = labels(db, settings.keywords)
                membership = dict(db.execute("SELECT id,c FROM selected"))
                indices = [membership[str(k)] for k in graph.vs["id"]]
                graph.vs["ClusterIndex"] = indices
                graph.vs["ClusterName"] = [names[c]["name"] for c in indices]
                return graph_to_network(graph)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(503, "Verifique os recursos do NLTK.") from exc


@router.get("/collections/{uid}/works/{work_id}")
def local_details(d: Dir, work_id: str):
    if status(d)["status"] != "ready":
        raise HTTPException(409, "Aguarde a análise.")
    with closing(sqlite3.connect(d / "analysis.sqlite")) as db:
        row = db.execute(
            "SELECT title,doi,abstract FROM papers WHERE id=?",
            ("https://openalex.org/" + work_id,),
        ).fetchone()
    if not row:
        raise HTTPException(404, "Trabalho ausente na coleta.")
    return dict(zip(("title", "doi", "abstract"), row))
