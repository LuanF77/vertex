"""Análise reprodutível de um corpus local. Apenas IDs e topologia são necessários no igraph."""

import html
import json
import os
import re
import sqlite3
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import batched
from pathlib import Path
from typing import Literal

import igraph as ig
from pydantic import BaseModel, ConfigDict, Field

from .ml.apply_bardosova import _select_keywords, infomap_apply
from .abstracts import abstract_text
from .ml.word_lemmatizer import FILES_DIRECTORY, tokenize_string, tokenizer_input


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    component: Literal["giant", "connected", "all"] = "giant"
    text: Literal["both", "title", "abstract"] = "both"
    storage: Literal["auto", "sqlite", "ram"] = "auto"
    flow: Literal["undirected", "directed"] = "undirected"
    markov: float = Field(default=1, ge=0.01, le=100)
    tfidf_threshold: float = Field(default=0.2, ge=0.000001, le=1)
    specter_threshold: float = Field(default=0.7, ge=0.000001, le=1)
    neighbors: int = Field(default=10, ge=1, le=100)
    block: int = Field(default=128, ge=1, le=2048)
    trials: int = Field(default=100, ge=1, le=1000)
    seed: int = Field(default=123, gt=0, lt=2**32)
    keywords: int = Field(default=10, ge=1, le=100)
    ngrams: int = Field(default=3, ge=1, le=5)
    clean: bool = True
    stop: bool = True
    lemma: bool = True
    ignore: str = Field(default="", max_length=5000)


def clean_text(s):
    s = html.unescape(s or "")
    s = re.sub(
        r"</?(?:sub|sup|i|b|em|strong|italic|bold|span)\b[^>]*>", "", s, flags=re.I
    )
    return " ".join(
        re.sub(
            r"</?[a-zA-Z][\w:.-]*(?:\s+[\w:-]+(?:\s*=\s*(?:\"[^\"]*\"|'[^']*'))?)*\s*/?>|https?://\S+",
            " ",
            s,
        ).split()
    )


def build(db, pages, similarity=False):
    db.execute(
        "CREATE TABLE papers(id TEXT PRIMARY KEY,title,abstract,doi,year,citations,topic,authors,institutions)"
    )

    def rows():
        for page in pages:
            with page.open() as f:
                for line in f:
                    w = json.loads(line)
                    yield (
                        w["id"],
                        w.get("title") or "",
                        abstract_text(w.get("abstract_inverted_index")),
                        w.get("doi"),
                        w.get("publication_year"),
                        w.get("cited_by_count", 0),
                        (w.get("primary_topic") or {}).get("display_name")
                        or "Sem tópico",
                        "; ".join(
                            dict.fromkeys(
                                a["author"]["display_name"]
                                for a in w.get("authorships", [])
                                if (a.get("author") or {}).get("display_name")
                            )
                        ),
                        "; ".join(
                            dict.fromkeys(
                                i["display_name"]
                                for a in w.get("authorships", [])
                                for i in a.get("institutions", [])
                                if i.get("display_name")
                            )
                        ),
                    )

    for batch in batched(rows(), 1000):
        db.executemany("INSERT OR IGNORE INTO papers VALUES(?,?,?,?,?,?,?,?,?)", batch)
    if similarity:
        db.commit()
        return None
    ids = {
        k: i
        for i, (k,) in enumerate(db.execute("SELECT id FROM papers ORDER BY rowid"))
    }
    g = ig.Graph(n=len(ids), directed=True, vertex_attrs={"id": list(ids)})

    def edges():
        visited = set()
        for page in pages:
            with page.open() as f:
                for line in f:
                    w = json.loads(line)
                    k = w["id"]
                    if k in visited:
                        continue
                    visited.add(k)
                    for other in dict.fromkeys(w["referenced_works"]):
                        if other in ids and other != k:
                            yield ids[k], ids[other]

    for batch in batched(edges(), 50000):
        g.add_edges(batch)
    db.commit()
    return g


def choose_mode(size):
    budget = int(os.getenv("VH_RAM_MB", "512")) * 1048576
    try:
        for name in ("max", "high"):
            value = Path("/sys/fs/cgroup/memory." + name).read_text().strip()
            if value.isdigit():
                budget = min(
                    budget,
                    max(
                        0,
                        int(value)
                        - int(Path("/sys/fs/cgroup/memory.current").read_text()),
                    )
                    // 3,
                )
    except OSError:
        pass
    return "sqlite" if size * 80 > budget else "ram"


def analyze(db, g, s, notify, weights=None, signature=""):
    if s.component != "all":
        g.delete_vertices([i for i, d in enumerate(g.degree()) if not d])
    if not g.vcount():
        raise ValueError("Sem nós para este recorte. Escolha a rede completa.")
    if s.component == "giant":
        g = g.connected_components(mode="weak").giant()
    db.execute("CREATE TABLE selected(id TEXT PRIMARY KEY,c INTEGER)")
    db.executemany("INSERT INTO selected VALUES(?,NULL)", ((k,) for k in g.vs["id"]))
    n = g.vcount()
    coverage, size = (
        db.execute("""SELECT sum(abstract!=''),sum(length(title)+length(abstract))
        FROM selected JOIN papers USING(id)""").fetchone()
    )
    mode = choose_mode(size) if s.storage == "auto" else s.storage
    notify(stage="Infomap", coverage=coverage, n=n, mode=mode)
    modules = infomap_apply(
        g,
        weights=weights,
        seed=s.seed,
        num_trials=s.trials,
        markov_time=s.markov,
        flow=s.flow if g.is_directed() else "undirected",
    )[0]
    groups = defaultdict(list)
    for i, (m, degree) in enumerate(zip(modules, g.degree())):
        groups[m if degree else f"isolated-{i}"].append(i)
    groups = sorted(groups.values(), key=lambda a: (-len(a), a[0]))
    ids = g.vs["id"]
    db.execute(
        "CREATE TABLE frequencies(cluster_index INTEGER,token TEXT,frequency INTEGER,PRIMARY KEY(cluster_index,token)) WITHOUT ROWID"
    )
    db.execute(
        "CREATE TABLE corpus_frequencies(token TEXT PRIMARY KEY,frequency INTEGER)"
    )
    for c, group in enumerate(groups):
        db.executemany(
            "UPDATE selected SET c=? WHERE id=?", ((c, ids[i]) for i in group)
        )
    db.execute("CREATE TABLE progress(signature,processed,mode)")
    db.execute("INSERT INTO progress VALUES(?,0,?)", (signature, mode))
    db.execute("CREATE INDEX membership ON selected(c)")
    db.execute("CREATE TABLE links(source,target,weight)")
    db.executemany(
        "INSERT INTO links VALUES(?,?,?)",
        ((ids[e.source], ids[e.target], e[weights] if weights else None) for e in g.es),
    )
    db.commit()
    tokenize(db, s, notify)
    return g


def resumable(db, signature):
    try:
        return db.execute("SELECT signature FROM progress").fetchone() == (signature,)
    except sqlite3.OperationalError:
        return False


def tokenize(db, s, notify):
    processed, mode = db.execute("SELECT processed,mode FROM progress").fetchone()
    n, coverage = db.execute(
        "SELECT count(*),sum(abstract!='') FROM selected JOIN papers USING(id)"
    ).fetchone()
    notify(stage="Tokenização", processed=processed, mode=mode, n=n, coverage=coverage)
    context = tokenizer_input()
    context["ignoreSet"] = context["ignoreSet"].union(
        x.strip().lower() for x in s.ignore.split(",") if x.strip()
    )
    total = Counter()
    if mode == "ram" and processed:
        total.update(
            dict(
                db.execute(
                    "SELECT token,sum(frequency) FROM frequencies GROUP BY token"
                )
            )
        )
    # A ordenação é estável entre reinícios. Progresso e frequências usam a mesma transação.
    rows = db.execute(
        """SELECT c,title,abstract FROM selected JOIN papers USING(id)
                       ORDER BY selected.c,selected.rowid LIMIT -1 OFFSET ?""",
        (processed,),
    )
    for batch in batched(rows, 256):
        counts = Counter()
        for c, title, abstract in batch:
            fields = (
                (title, abstract)
                if s.text == "both"
                else (title if s.text == "title" else abstract,)
            )
            tokens = set()
            for value in fields:
                for terms in tokenize_string(
                    clean_text(value) if s.clean else value,
                    s.ngrams,
                    context,
                    s.stop,
                    s.lemma,
                ):
                    tokens.update(terms)
            counts.update((c, t) for t in tokens)
            if mode == "ram":
                total.update(tokens)
        db.executemany(
            """INSERT INTO frequencies VALUES(?,?,?) ON CONFLICT(cluster_index,token)
            DO UPDATE SET frequency=frequency+excluded.frequency""",
            ((c, t, v) for (c, t), v in counts.items()),
        )
        processed += len(batch)
        db.execute("UPDATE progress SET processed=?", (processed,))
        db.commit()
        notify(stage="Tokenização", processed=processed)
    db.execute("DELETE FROM corpus_frequencies")
    if mode == "ram":
        db.executemany("INSERT INTO corpus_frequencies VALUES(?,?)", total.items())
    else:
        db.execute(
            "INSERT INTO corpus_frequencies SELECT token,sum(frequency) FROM frequencies GROUP BY token"
        )
    db.execute("DROP TABLE progress")
    db.commit()


def labels(db, count):
    n = db.execute("SELECT count(*) FROM selected").fetchone()[0]
    out = []
    for c, size in db.execute("SELECT c,count(*) FROM selected GROUP BY c ORDER BY c"):
        # Busca novos candidatos apenas se a remoção de redundâncias exigir.
        limit = count * 2
        while True:
            scores = dict(
                db.execute(
                    """SELECT token,1.0*f.frequency/?-1.0*(a.frequency-f.frequency)/? AS score
              FROM frequencies f JOIN corpus_frequencies a USING(token)
              WHERE cluster_index=? ORDER BY score DESC,token LIMIT ?""",
                    (size, max(1, n - size), c, limit),
                )
            )
            terms = _select_keywords(scores, count)
            if len(terms) >= count or len(scores) < limit:
                break
            limit *= 2
        prefix = chr(65 + c) if c < 26 else f"{{{c}}}"
        out.append(dict(index=c, size=size, name=prefix + " - " + ", ".join(terms)))
    return out


def fingerprint(s):
    h = sha256(s.model_dump_json(exclude={"keywords"}).encode())
    for file in sorted(FILES_DIRECTORY.glob("*.txt")):
        h.update(file.read_bytes())
    return h.hexdigest()
