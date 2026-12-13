import json
import sqlite3
from types import SimpleNamespace
from contextlib import closing
import numpy as np
import pytest
from app import block_similarity as engine
from app.similarity import build_similarity_network
from app.openalex import OpenAlexResponse, SearchRequest
from app.research import Settings, build, analyze
from app.exports import export


def fixture(path):
    docs = []
    for i in range(31):
        abstract = (
            {"graph": [0], "science": [1], chr(97 + i % 7) + "node": [2]}
            if i != 30
            else {}
        )
        docs.append(
            dict(
                id=f"https://openalex.org/W{i}",
                title="Graph " + ("diamond" if i % 2 else "network"),
                abstract_inverted_index=abstract,
                authorships=[
                    dict(
                        author=dict(display_name="Vitor"),
                        institutions=[dict(display_name="USP")],
                    )
                ],
            )
        )
    path.write_text("".join(json.dumps(w) + "\n" for w in docs))
    return OpenAlexResponse.model_validate(
        dict(meta=dict(count=len(docs), next_cursor=None), results=docs)
    )


@pytest.mark.parametrize("block", [1, 7, 64])
def test_reference(tmp_path, block):
    page = tmp_path / "page"
    response = fixture(page)
    original = build_similarity_network(
        response, SearchRequest(query="test", network_type="similarity")
    )
    expected = {(e.source, e.target): getattr(e, "weight") for e in original.links}
    with closing(sqlite3.connect(":memory:")) as db:
        build(db, [page], True)
        graph = engine.similarity_graph(
            db, tmp_path, "fixture", "tfidf", Settings(block=block), lambda **k: None
        )
        actual = {
            (graph.vs[e.source]["id"], graph.vs[e.target]["id"]): e["weight"]
            for e in graph.es
        }
        assert expected == actual
        assert graph.degree(30) == 0 and not graph.is_directed()


def test_semantic_cache(tmp_path, monkeypatch):
    class Model:
        tokenizer = SimpleNamespace(sep_token="[SEP]")

        def encode(self, batch, **kwargs):
            return np.array(
                [[1.0, 0.0] if "diamond" in t else [0.0, 1.0] for t in batch]
            )

    monkeypatch.setattr(engine, "load_specter", lambda: Model())
    page = tmp_path / "input"
    fixture(page)
    with closing(sqlite3.connect(":memory:")) as db:
        build(db, [page], True)
        first = engine.similarity_graph(
            db, tmp_path, "fixture", "specter", Settings(neighbors=2), lambda **k: None
        )
        monkeypatch.setattr(
            engine, "load_specter", lambda: pytest.fail("cache ignorado")
        )
        second = engine.similarity_graph(
            db, tmp_path, "fixture", "specter", Settings(neighbors=3), lambda **k: None
        )
        assert first.ecount() < second.ecount() and set(first.es["weight"]) == {1.0}


def test_weighted_export(tmp_path, monkeypatch):
    monkeypatch.setattr("app.research.tokenizer_input", lambda: {"ignoreSet": set()})
    monkeypatch.setattr(
        "app.research.tokenize_string", lambda text, *a: [set(text.split())]
    )
    page = tmp_path / "page"
    fixture(page)
    with closing(sqlite3.connect(":memory:")) as db:
        build(db, [page], True)
        s = Settings(component="all", trials=2)
        g = engine.similarity_graph(
            db, tmp_path, "fixture", "tfidf", s, lambda **k: None
        )
        analyze(db, g, s, lambda **k: None, weights="weight")
        meta = {
            "id": "example",
            "settings": s.model_dump(),
            "relation": "similarity",
            "usage": None,
        }
        export(db, tmp_path / "result", "json", meta)
        data = json.loads((tmp_path / "result").read_text())
        assert not data["directed"] and "usage" not in data["graph"]
        assert data["nodes"][0]["institutions"] == "USP"
        assert [e["weight"] for e in data["links"]] == g.es["weight"]
        export(db, tmp_path / "network", "xnet", meta, 0)
        assert '#e "weight" f' in (tmp_path / "network").read_text()
