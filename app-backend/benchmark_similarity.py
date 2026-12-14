"""Compara o TF-IDF original e o cálculo em blocos com os mesmos registros sintéticos."""

from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
import sqlite3
from app.block_similarity import similarity_graph
from app.research import Settings
from app.openalex import OpenAlexResponse, SearchRequest
from app.similarity import build_similarity_network


def word(i):
    return chr(97 + i % 26) + chr(97 + (i // 26) % 26) + chr(97 + (i // 676) % 26)


parser = ArgumentParser()
parser.add_argument("n", type=int)
parser.add_argument("--original", action="store_true")
args = parser.parse_args()
docs = [
    dict(
        id=f"https://openalex.org/W{i}",
        title="Network " + word(i % 90),
        abstract_inverted_index={
            "study": [0],
            "topic" + word(i % 65): [1],
            "area" + word(i % 30): [2],
            "item" + word(i): [3],
        },
    )
    for i in range(args.n)
]
response = OpenAlexResponse.model_validate(
    dict(meta=dict(count=args.n, next_cursor=None), results=docs)
)
with TemporaryDirectory() as folder:
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE papers(id,title,abstract)")
    db.executemany(
        "INSERT INTO papers VALUES(?,?,?)",
        ((w["id"], w["title"], " ".join(w["abstract_inverted_index"])) for w in docs),
    )
    start = perf_counter()
    if args.original:
        n = len(
            build_similarity_network(
                response, SearchRequest(query="test", network_type="similarity")
            ).links
        )
    else:
        n = similarity_graph(
            db,
            Path(folder),
            "sample",
            "tfidf",
            Settings.model_validate({}),
            lambda **k: None,
        ).ecount()
    print(
        args.n,
        "original" if args.original else "blocos",
        n,
        round(perf_counter() - start, 3),
    )
    db.close()
