"""Vizinhança exata em blocos. Nenhuma matriz quadrada de todo o corpus é persistida."""

from array import array
from collections import Counter
from contextlib import closing
import hashlib
import json
from pathlib import Path
import re
import sqlite3

import igraph as ig
import numpy as np
from scipy.sparse import csr_matrix
from .similarity import load_specter

REVISION = "2c68eeca61259b2dd70c3f2628219f925df7031a"
WORDS = re.compile(r"\b[^\W\d_]{2,}\b")


def lexical(db, n):
    vocab = {}
    values = array("d")
    indices = array("i")
    offsets = array("q", [0])
    for title, abstract in db.execute(
        "SELECT title,abstract FROM papers ORDER BY rowid"
    ):
        if abstract:
            for term, tf in Counter(
                WORDS.findall(f"{title} {abstract}".lower())
            ).items():
                indices.append(vocab.setdefault(term, len(vocab)))
                values.append(tf)
        offsets.append(len(values))
    matrix = csr_matrix(
        (np.asarray(values), np.asarray(indices), np.asarray(offsets)),
        shape=(n, len(vocab)),
    )
    df = np.bincount(matrix.indices, minlength=len(vocab))
    matrix.data[:] = (1 + np.log(matrix.data)) * (
        1 + np.log((n + 1) / (1 + df[matrix.indices]))
    )
    norms = np.sqrt(np.asarray(matrix.multiply(matrix).sum(axis=1)).ravel())
    matrix.data /= np.repeat(np.where(norms > 0, norms, 1), np.diff(matrix.indptr))
    return matrix, np.flatnonzero(norms)


def semantic(db, folder, corpus, notify):
    available = np.array(
        [
            i
            for i, (t, a) in enumerate(
                db.execute("SELECT title,abstract FROM papers ORDER BY rowid")
            )
            if a and WORDS.search((t + " " + a).lower())
        ],
        dtype=int,
    )
    if len(available) < 2:
        raise ValueError("SPECTER exige pelo menos dois trabalhos com resumo.")
    path = folder / f"{corpus}-{REVISION}.npy"
    if not path.exists():
        model = load_specter()
        tmp = path.with_suffix(".part")
        vectors = None
        batch = []
        start = 0
        for title, abstract in db.execute(
            "SELECT title,abstract FROM papers ORDER BY rowid"
        ):
            if not abstract or not WORDS.search((title + " " + abstract).lower()):
                continue
            batch.append(title + model.tokenizer.sep_token + abstract)
            if len(batch) < 16 and start + len(batch) < len(available):
                continue
            out = np.asarray(
                model.encode(
                    batch,
                    batch_size=16,
                    convert_to_numpy=True,
                    normalize_embeddings=True,
                    show_progress_bar=False,
                ),
                dtype=np.float32,
            )
            if vectors is None:
                vectors = np.lib.format.open_memmap(
                    tmp,
                    mode="w+",
                    dtype=np.float32,
                    shape=(len(available), out.shape[1]),
                )
            vectors[start : start + len(batch)] = out
            start += len(batch)
            batch.clear()
            notify(stage=f"SPECTER · {start}/{len(available)}")
        del vectors
        tmp.replace(path)
    return np.load(path, mmap_mode="r", allow_pickle=False), available


def top(row, i, k, threshold):
    row[i] = -np.inf
    candidates = np.flatnonzero(row >= threshold)
    if len(candidates) > k:
        scores = row[candidates]
        cutoff = np.partition(scores, -k)[-k]
        greater = candidates[scores > cutoff]
        candidates = np.concatenate(
            (greater, candidates[scores == cutoff][: k - len(greater)])
        )
    return candidates


def compute(db, cache, folder, corpus, method, s, notify):
    n = db.execute("SELECT count(*) FROM papers").fetchone()[0]
    if method == "tfidf":
        matrix, valid = lexical(db, n)
        matrix = matrix[valid]
        threshold = s.tfidf_threshold
    else:
        matrix, valid = semantic(db, folder, corpus, notify)
        threshold = s.specter_threshold
    m = len(valid)
    cache.execute(
        "CREATE TABLE pairs(a INTEGER,b INTEGER,w REAL, PRIMARY KEY(a,b)) WITHOUT ROWID"
    )
    cache.execute("CREATE TABLE info(missing INTEGER)")
    cache.execute("INSERT INTO info VALUES(?)", (n - m,))
    width = min(s.block, max(1, 32 * 1024**2 // max(1, 24 * m)))
    transposed = matrix.T.tocsr() if method == "tfidf" else matrix.T
    for start in range(0, m, width):
        scores = matrix[start : start + width] @ transposed
        if method == "tfidf":
            scores = scores.toarray()
        pairs = []
        for i, row in enumerate(scores, start):
            for j in top(row, i, s.neighbors, threshold):
                a, b = sorted((int(valid[i]), int(valid[j])))
                pairs.append((a, b, round(min(1.0, float(row[j])), 6)))
        cache.executemany("INSERT OR IGNORE INTO pairs VALUES(?,?,?)", pairs)
        cache.commit()
        notify(stage=f"Cosseno · {min(start + width, m)}/{m}")
    cache.commit()


def similarity_graph(db, folder: Path, corpus, method, s, notify):
    threshold = s.tfidf_threshold if method == "tfidf" else s.specter_threshold
    tag = hashlib.sha256(
        json.dumps([corpus, method, threshold, s.neighbors, REVISION, 1]).encode()
    ).hexdigest()
    path = folder / f"edges-{tag}.sqlite"
    if not path.exists():
        tmp = path.with_suffix(".part")
        tmp.unlink(missing_ok=True)
        notify(stage="Vetorização")
        with closing(sqlite3.connect(tmp)) as cache:
            compute(db, cache, folder, corpus, method, s, notify)
        tmp.replace(path)
    ids = [r[0] for r in db.execute("SELECT id FROM papers ORDER BY rowid")]
    g = ig.Graph(n=len(ids), directed=False, vertex_attrs={"id": ids})
    g.es["weight"] = []
    with closing(sqlite3.connect(path)) as cache:
        missing = cache.execute("SELECT missing FROM info").fetchone()[0]
        rows = cache.execute("SELECT a,b,w FROM pairs ORDER BY a,b")
        while batch := rows.fetchmany(50000):
            g.add_edges(
                [(a, b) for a, b, _ in batch],
                attributes={"weight": [w for _, _, w in batch]},
            )
    if method == "specter":
        notify(similarity_revision=REVISION)
    notify(
        missing_abstracts=missing,
        similarity_method=method,
        similarity_threshold=threshold,
        similarity_max_neighbors=s.neighbors,
    )
    return g
