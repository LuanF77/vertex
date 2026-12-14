import time
import zipfile

import pytest
from fastapi.testclient import TestClient

from app import collections_api as api
from app.main import app
from app.ml.word_lemmatizer import NLTK_DATA_DIRECTORY
from app.openalex import OpenAlexResponse
from app.research import clean_text


def test_clean():
    assert (
        clean_text("H<sub>2</sub>O &amp; a < b > c https://x.org") == "H2O & a < b > c"
    )


@pytest.mark.parametrize("mode", ["sqlite", "ram"])
def test_pipeline(tmp_path, monkeypatch, mode):
    monkeypatch.setenv("VH_DATA", str(tmp_path))
    if not (NLTK_DATA_DIRECTORY / "tokenizers/punkt_tab").exists():
        monkeypatch.setattr(
            "app.research.tokenizer_input", lambda: {"ignoreSet": set()}
        )
        monkeypatch.setattr(
            "app.research.tokenize_string", lambda s, *args: [set(s.split())]
        )
    calls = []

    async def pages(search, k, start, abstracts):
        calls.append(start)
        assert abstracts
        for i in range(0 if start == "*" else 1, 2):
            prefix = "https://openalex.org/W"
            yield OpenAlexResponse.model_validate(
                dict(
                    meta=dict(count=5, next_cursor="second" if not i else None),
                    results=[
                        dict(
                            id=prefix + str(j),
                            title="Diamond center",
                            abstract_inverted_index={"magnetic": [0], "sensing": [1]},
                            referenced_works=[
                                prefix + str(j),
                                prefix + str(j - 1),
                                prefix + str(j - 1),
                            ]
                            if j < 5
                            else [],
                        )
                        for j in ([1, 2] if not i else [3, 4, 5])
                    ],
                )
            )

    monkeypatch.setattr(api, "iter_work_pages", pages)
    h = {"X-Vertex-Session": "a" * 64, "X-OpenAlex-Key": "example"}
    with TestClient(app, headers=h) as client:
        url = "/api/collections"
        s = dict(storage=mode, trials=2, component="all", ngrams=1, clean=False, stop=False, lemma=False)
        res = client.post(url, json=dict(search=dict(query="test"), settings=s))
        assert res.status_code == 200, res.text
        fixed = dict(component="giant", storage="auto", trials=100, ngrams=3,
                     clean=True, stop=True, lemma=True)
        assert fixed.items() <= res.json()["settings"].items()
        uid = res.json()["id"]
        item = url + "/" + uid

        def wait():
            state = {}
            for _ in range(600):
                state = client.get(url).json()[0]
                if state["status"] not in ("queued", "running"):
                    break
                time.sleep(0.05)
            assert state["status"] == "ready", state
            return state

        state = wait()
        assert client.get(item + "/works/W1").json()["abstract"] == "magnetic sensing"
        assert state["coverage"] == 4 and state["edges"] == 3
        assert client.get(url, headers={"X-Vertex-Session": "b" * 64}).json() == []
        assert "magnetic" in client.get(item + "/data").text
        for ext in ["view", "json", "sqlite", "jsonl", "csv", "txt", "xlsx", "xnet"]:
            result = client.get(item + "/export/" + ext)
            assert result.status_code == 200 and result.content
            if ext == "xlsx":
                import io

                assert zipfile.ZipFile(io.BytesIO(result.content)).testzip() is None
            if ext == "view":
                assert "abstract" not in result.json()["nodes"][0]
            if ext == "json":
                assert len(result.json()["links"]) == 3
        s["keywords"] = 2
        client.post(item + "/run", json=s)
        wait()
        assert calls == ["*"]
        next(tmp_path.glob("*/*/0000001.jsonl")).unlink()
        client.post(item + "/run", json=s)
        wait()
        assert calls == ["*", "second"]
        client.post(item + "/run?cluster=0", json=s)
        assert wait()["n"] <= 4
        copy = client.post(
            item + "/run?copy=true", json={**s, "markov": 0.8, "flow": "directed"}
        )
        assert copy.status_code == 200
        assert wait()["n"] == 4
        assert calls == ["*", "second"]
        network = dict(
            nodes=[dict(id=i, title="Carbon dots", abstract="Acid") for i in range(3)],
            links=[dict(source=0, target=1)],
        )
        imported = client.post(
            "/api/research/import",
            json=dict(network=network, settings={**s, "component": "connected"}),
        )
        assert imported.status_code == 200
        assert len(imported.json()["nodes"]) == 2


@pytest.mark.parametrize("mode", ["sqlite", "ram"])
def test_token_resume(monkeypatch, mode):
    import sqlite3

    from app import research

    monkeypatch.setattr(research, "tokenizer_input", lambda: {"ignoreSet": set()})
    seen = []

    def tokens(s, *args):
        seen.append(s)
        return [set(s.split())]

    monkeypatch.setattr(research, "tokenize_string", tokens)
    db = sqlite3.connect(":memory:")
    db.executescript("""CREATE TABLE progress(signature,processed,mode);
        CREATE TABLE papers(id TEXT PRIMARY KEY,title,abstract);
        CREATE TABLE selected(id TEXT PRIMARY KEY,c);
        CREATE TABLE frequencies(cluster_index,token,frequency,PRIMARY KEY(cluster_index,token));
        CREATE TABLE corpus_frequencies(token,frequency);""")
    db.execute("INSERT INTO progress VALUES('key',0,?)", (mode,))
    db.executemany(
        "INSERT INTO papers VALUES(?, 'diamond diamond','diamond')",
        ((str(i),) for i in range(300)),
    )
    db.execute("INSERT INTO selected SELECT id,0 FROM papers")

    def interrupt(**values):
        if values["processed"] == 256:
            raise InterruptedError

    with pytest.raises(InterruptedError):
        research.tokenize(db, research.Settings(), interrupt)
    assert research.resumable(db, "key")
    research.tokenize(db, research.Settings(), lambda **values: None)
    assert db.execute("SELECT * FROM corpus_frequencies").fetchall() == [
        ("diamond", 300)
    ]
    assert len(seen) == 600
    db.close()

def test_server_balance_private(monkeypatch):
    monkeypatch.setenv("OPENALEX_API_KEY", "server")
    with TestClient(app) as client:
        for h in ({}, {"X-OpenAlex-Key": "   "}):
            assert client.get("/api/openalex/usage", headers=h).status_code == 403
            assert client.post("/api/collections/estimate", headers=h,
                               json={"query": "test"}).status_code == 403
    assert api.personal_key(" example ") == "example"


def test_citing_author_is_not_silently_misinterpreted_by_persistent_collections(tmp_path, monkeypatch):
    monkeypatch.setenv('VH_DATA', str(tmp_path))
    headers = {'X-Vertex-Session': 'a' * 64, 'X-OpenAlex-Key': 'example'}
    with TestClient(app, headers=headers) as client:
        search = {'cited_author_id': 'A123'}
        estimate = client.post('/api/collections/estimate', json=search)
        assert estimate.status_code == 422
        assert 'busca de citantes' in estimate.json()['detail']
        create = client.post('/api/collections', json={'search': search, 'settings': {}})
        assert create.status_code == 422
        assert 'busca de citantes' in create.json()['detail']


def test_persistent_collections_reject_multiple_cited_authors(tmp_path, monkeypatch):
    monkeypatch.setenv('VH_DATA', str(tmp_path))
    headers = {'X-Vertex-Session': 'a' * 64, 'X-OpenAlex-Key': 'example'}
    with TestClient(app, headers=headers) as client:
        search = {'cited_author_ids': ['A123', 'A456']}
        assert client.post('/api/collections/estimate', json=search).status_code == 422
        assert client.post('/api/collections', json={'search':search,'settings':{}}).status_code == 422
