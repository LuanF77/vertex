import asyncio
import importlib
import json

from fastapi.testclient import TestClient
import httpx2 as httpx
import pytest

from app.main import app
from app import openalex

client = TestClient(app)


def works_response():
    return {
        "meta": {"count": 3, "next_cursor": None},
        "results": [
            {"id": "https://openalex.org/W1", "title": "Graph neural networks", "doi": "https://doi.org/10.123/example", "referenced_works": ["https://openalex.org/W2", "https://openalex.org/W2", "https://openalex.org/W1", "https://openalex.org/W999"]},
            {"id": "https://openalex.org/W2", "title": "Graph machine learning", "referenced_works": ["https://openalex.org/W1"]},
            {"id": "https://openalex.org/W3", "title": None},
        ],
    }


@pytest.fixture(autouse=True)
def api_key(monkeypatch):
    monkeypatch.setenv("OPENALEX_API_KEY", "test-key")


def mock_openalex(monkeypatch, handler):
    real_client = httpx.AsyncClient
    monkeypatch.setattr(openalex.httpx, "AsyncClient", lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs))


def events(response):
    assert response.headers["content-type"].startswith("application/x-ndjson")
    return [json.loads(line) for line in response.text.splitlines() if line.strip()]


def test_cursor_pagination_crosses_10000_without_limiting_and_preserves_query(monkeypatch):
    query = '(cancer OR tumor) AND "machine learning"'
    calls = []
    total = 10103

    def handler(request):
        assert request.headers["Authorization"] == "Bearer test-key"
        assert request.url.params["search.title_and_abstract"] == query
        assert request.url.params["per_page"] == "100"
        assert "api_key" not in request.url.params
        cursor = request.url.params["cursor"]
        start = 0 if cursor == "*" else int(cursor)
        calls.append(start)
        end = min(start + 100, total)
        return httpx.Response(200, json={
            "meta": {"count": total, "next_cursor": str(end) if end < total else None},
            "results": [{"id": f"https://openalex.org/W{i}"} for i in range(start, end)],
        })

    mock_openalex(monkeypatch, handler)

    async def collect():
        search = openalex.SearchRequest(query=query)
        return [page async for page in openalex.iter_work_pages(search, "test-key") if isinstance(page, openalex.OpenAlexResponse)]

    pages = asyncio.run(collect())
    assert sum(len(page.results) for page in pages) == total
    assert len(pages) == 102
    assert calls[-1] == 10100


def test_citation_network_keeps_real_direction_attributes_and_isolates():
    data = works_response()
    data["results"].append({"id": "https://openalex.org/W1", "title": "duplicate"})
    network = openalex.build_citation_network(openalex.OpenAlexResponse.model_validate(data), openalex.SearchRequest(query="graph"))
    assert network.directed
    assert [node.id for node in network.nodes] == ["https://openalex.org/W1", "https://openalex.org/W2", "https://openalex.org/W3"]
    assert network.nodes[0].title == "Graph neural networks"
    assert network.nodes[0].model_extra is not None
    assert network.nodes[0].model_extra["doi"] == "https://doi.org/10.123/example"
    assert [(link.source, link.target) for link in network.links] == [("https://openalex.org/W1", "https://openalex.org/W2"), ("https://openalex.org/W2", "https://openalex.org/W1")]
    assert network.graph["isolated_papers"] == 1
    assert network.graph["collection_complete"] is True
    assert "limit" not in network.graph


def test_stream_progresses_across_pages_then_runs_model_without_saving(context, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    data = works_response()

    def handler(request):
        first = request.url.params["cursor"] == "*"
        return httpx.Response(200, json={
            "meta": {"count": 3, "next_cursor": "next" if first else None},
            "results": data["results"][:2] if first else data["results"][2:],
        })

    mock_openalex(monkeypatch, handler)
    model = importlib.import_module("app.ml.apply_bardosova")
    monkeypatch.setattr(model, "load_tokenizer_input", lambda: context)
    response = client.post("/api/networks/search", json={"query": '  "graph neural networks"  '})
    stream = events(response)
    progress = [event for event in stream if event["type"] == "progress"]
    assert [event["completed"] for event in progress if event["stage"] == "collecting"] == [0, 2, 3]
    assert [event["stage"] for event in progress][-3:] == ["building", "clustering", "transferring"]
    result = stream[-1]["network"]
    assert [node["id"] for node in result["nodes"]] == ["https://openalex.org/W1", "https://openalex.org/W2"]
    assert len(result["links"]) == 2
    assert result["graph"]["query"] == '"graph neural networks"'
    assert result["graph"]["cluster_count"] == 1
    assert result["graph"]["total_results"] == 3
    assert result["graph"]["collected_papers"] == 3
    assert result["graph"]["plotted_papers"] == 2
    assert result["graph"]["isolated_papers"] == 1
    assert result["graph"]["disconnected_papers"] == 0
    assert result["graph"]["collection_complete"] is True
    assert all("ClusterName" in node for node in result["nodes"])
    assert all(value is not None for node in result["nodes"] for value in node.values())
    assert result["graph"]["openalex_usage"]["credits"] is None
    assert result["graph"]["openalex_usage"]["credits_complete"] is False
    assert list(tmp_path.iterdir()) == []


def test_missing_key_fails_before_starting_collection(monkeypatch):
    monkeypatch.delenv("OPENALEX_API_KEY", raising=False)
    response = client.post("/api/networks/search", json={"query": "graph"})
    assert response.status_code == 503
    assert "OPENALEX_API_KEY" in response.json()["detail"]


def test_search_collects_all_papers_but_only_clusters_the_largest_component(context, monkeypatch):
    data = works_response()
    data["meta"]["count"] = 6
    data["results"].extend([
        {"id": "https://openalex.org/W4", "title": "Graph network", "referenced_works": ["https://openalex.org/W1"]},
        {"id": "https://openalex.org/W5", "title": "Other paper", "referenced_works": ["https://openalex.org/W6"]},
        {"id": "https://openalex.org/W6", "title": "Other topic"},
    ])
    mock_openalex(monkeypatch, lambda request: httpx.Response(200, json=data))
    model = importlib.import_module("app.ml.apply_bardosova")
    monkeypatch.setattr(model, "load_tokenizer_input", lambda: context)
    stream = events(client.post("/api/networks/search", json={"query": "graph"}))
    assert any(event.get("stage") == "collecting" and event["completed"] == 6 for event in stream)
    result = stream[-1]["network"]
    assert [node["id"] for node in result["nodes"]] == ["https://openalex.org/W1", "https://openalex.org/W2", "https://openalex.org/W4"]
    assert len(result["links"]) == 3
    assert result["graph"]["total_results"] == result["graph"]["collected_papers"] == 6
    assert result["graph"]["plotted_papers"] == 3
    assert result["graph"]["isolated_papers"] == 1
    assert result["graph"]["disconnected_papers"] == 2
    assert result["graph"]["collection_complete"] is True


def test_zero_matches_return_error_event(monkeypatch):
    mock_openalex(monkeypatch, lambda request: httpx.Response(200, json={"meta": {"count": 0, "next_cursor": None}, "results": []}))
    stream = events(client.post("/api/networks/search", json={"query": "not found"}))
    assert stream[-1]["type"] == "error"
    assert stream[-1]["status"] == 404
    assert not any(event["type"] == "network" for event in stream)


def test_all_isolated_papers_return_error_instead_of_an_empty_network(monkeypatch):
    data = works_response()
    for work in data["results"]:
        work["referenced_works"] = []
    mock_openalex(monkeypatch, lambda request: httpx.Response(200, json=data))
    stream = events(client.post("/api/networks/search", json={"query": "graph"}))
    assert stream[-1]["type"] == "error"
    assert stream[-1]["status"] == 422
    assert "não possui nós conectados" in stream[-1]["message"]
    assert not any(event["type"] == "network" for event in stream)


@pytest.mark.parametrize("status, expected", [(400, 422), (401, 503), (403, 503), (429, 429), (500, 502)])
def test_upstream_errors_never_emit_partial_networks_or_credentials(monkeypatch, status, expected):
    mock_openalex(monkeypatch, lambda request: httpx.Response(status, json={"error": "test-key"}))
    response = client.post("/api/networks/search", json={"query": "graph"})
    stream = events(response)
    assert stream[-1]["status"] == expected
    assert "test-key" not in response.text
    assert not any(event["type"] == "network" for event in stream)


@pytest.mark.parametrize("error, expected", [(httpx.ReadTimeout("slow"), 504), (httpx.ConnectError("offline"), 502)])
def test_connection_errors_and_timeouts(monkeypatch, error, expected):
    def handler(request):
        raise error

    mock_openalex(monkeypatch, handler)
    stream = events(client.post("/api/networks/search", json={"query": "graph"}))
    assert stream[-1]["status"] == expected


@pytest.mark.parametrize("mode", ["incomplete", "repeated_cursor", "empty_before_end", "bad_data"])
def test_invalid_or_incomplete_pagination_never_generates_a_network(monkeypatch, mode):
    data = works_response()

    def handler(request):
        if mode == "bad_data":
            return httpx.Response(200, json={"results": [{"id": "bad"}]})
        return httpx.Response(200, json={
            "meta": {"count": 10, "next_cursor": None if mode == "incomplete" else "*"},
            "results": [] if mode == "empty_before_end" else data["results"],
        })

    mock_openalex(monkeypatch, handler)
    stream = events(client.post("/api/networks/search", json={"query": "graph"}))
    assert stream[-1]["status"] == 502
    assert not any(event["type"] == "network" for event in stream)


def test_error_on_later_page_keeps_first_page_from_becoming_a_network(monkeypatch):
    data = works_response()

    def handler(request):
        if request.url.params["cursor"] != "*":
            return httpx.Response(429)
        return httpx.Response(200, json={"meta": {"count": 10, "next_cursor": "next"}, "results": data["results"]})

    mock_openalex(monkeypatch, handler)
    stream = events(client.post("/api/networks/search", json={"query": "graph"}))
    assert stream[1]["completed"] == 3
    assert stream[-1]["status"] == 429
    assert not any(event["type"] == "network" for event in stream)


@pytest.mark.parametrize("body", [
    {}, {"query": " "}, {"query": "x" * 501}, {"query": "graph", "limit": 100},
    {"author_id": "I123"}, {"institution_id": "https://example.org/I123"},
    {"country_code": "BRA"}, {"address": "Lisboa, publication_year:2024"},
    {"author_ids": []}, {"author_ids": ["A1", "I123"]},
    {"institution_ids": ["I1", "I2|I3"]}, {"country_codes": ["BR", "BRA"]},
    {"author_id": "A1", "author_ids": ["A2"]},
    {"country_codes": ["BR"] * 101},
])
def test_invalid_queries_or_legacy_limit_are_rejected(body):
    assert client.post("/api/networks/search", json=body).status_code == 422


@pytest.mark.parametrize(("criteria", "expected_filter"), [
    ({"author_id": "https://openalex.org/A123"}, "authorships.author.id:A123"),
    ({"institution_id": "I456"}, "authorships.institutions.id:I456"),
    ({"country_code": "br"}, "authorships.countries:BR"),
    ({"address": '"São Paulo", Brasil'}, 'raw_affiliation_strings.search:"São Paulo", Brasil'),
    (
        {"query": '(graph OR network) AND "machine learning"', "author_id": "A123", "institution_id": "I456", "country_code": "BR", "address": '"São Paulo"'},
        'authorships.author.id:A123,authorships.institutions.id:I456,authorships.countries:BR,raw_affiliation_strings.search:"São Paulo"',
    ),
    (
        {"author_ids": ["A123", "https://openalex.org/A456", "https://openalex.org/A123", "A789", "A101", "A102"]},
        "authorships.author.id:A123|A456|A789|A101|A102",
    ),
    (
        {
            "query": "graph",
            "author_ids": ["A123", "A456"],
            "institution_ids": ["I123", "I456"],
            "country_codes": ["br", "AR"],
            "address": '"São Paulo" OR "Buenos Aires"',
        },
        'authorships.author.id:A123|A456,authorships.institutions.id:I123|I456,authorships.countries:BR|AR,raw_affiliation_strings.search:"São Paulo" OR "Buenos Aires"',
    ),
])
def test_fielded_search_preserves_filters_across_pages(criteria, expected_filter, context, monkeypatch):
    data = works_response()
    cursors = []

    def handler(request):
        assert request.url.path == "/works"
        params = request.url.params
        assert params["filter"] == expected_filter
        assert params.get("search.title_and_abstract") == criteria.get("query")
        cursors.append(params["cursor"])
        first = params["cursor"] == "*"
        return httpx.Response(200, json={
            "meta": {"count": 3, "next_cursor": "next" if first else None},
            "results": data["results"][:2] if first else data["results"][2:],
        })

    mock_openalex(monkeypatch, handler)
    model = importlib.import_module("app.ml.apply_bardosova")
    monkeypatch.setattr(model, "load_tokenizer_input", lambda: context)
    stream = events(client.post("/api/networks/search", json=criteria))
    assert cursors == ["*", "next"]
    graph = stream[-1]["network"]["graph"]
    if "query" in criteria:
        assert graph["query"] == criteria["query"]
    else:
        assert "query" not in graph
    expected_metadata = {key: value for key, value in criteria.items() if key != "query"}
    if "country_code" in expected_metadata:
        expected_metadata["country_code"] = expected_metadata["country_code"].upper()
    if "country_codes" in expected_metadata:
        expected_metadata["country_codes"] = [code.upper() for code in expected_metadata["country_codes"]]
    assert graph["search_filters"] == expected_metadata
    assert graph["collected_papers"] == 3


@pytest.mark.parametrize(("entity", "entity_id", "query", "upstream_query"), [
    ("authors", "A123", "Pesquisa São Paulo", "Pesquisa São Paulo"),
    ("institutions", "I456", "Pesquisa São Paulo", "Pesquisa São Paulo"),
    ("authors", "A123", "0000-0002-1694-233x", "https://orcid.org/0000-0002-1694-233X"),
])
def test_entity_suggestions_return_disambiguation(entity, entity_id, query, upstream_query, monkeypatch):
    suggestion = {"id": f"https://openalex.org/{entity_id}", "display_name": "Nome de exemplo", "hint": "São Paulo, Brasil"}

    def handler(request):
        assert request.url.path == f"/autocomplete/{entity}"
        assert request.url.params["q"] == upstream_query
        assert request.headers["Authorization"] == "Bearer test-key"
        return httpx.Response(200, json={"results": [{**suggestion, "works_count": 10}]})

    mock_openalex(monkeypatch, handler)
    response = client.get(f"/api/networks/search/suggestions/{entity}", params={"q": f" {query} "})
    assert response.status_code == 200
    assert response.json() == [suggestion]


def test_temporary_limit_resumes_same_cursor_and_preserves_papers_and_usage(context, monkeypatch):
    data = works_response()
    calls = []
    sleeps = []

    async def sleep(seconds):
        sleeps.append(seconds)

    def handler(request):
        cursor = request.url.params["cursor"]
        calls.append(cursor)
        if cursor == "next" and calls.count("next") == 1:
            return httpx.Response(429, headers={"Retry-After": "2", "X-RateLimit-Credits-Used": "0"}, json={"error": "new_account_rate_limit", "message": "New account: wait 2 seconds"})
        first = cursor == "*"
        return httpx.Response(200, headers={"X-RateLimit-Credits-Used": "10"}, json={
            "meta": {"count": 3, "next_cursor": "next" if first else None},
            "results": data["results"][:2] if first else data["results"][2:],
        })

    monkeypatch.setattr(openalex.asyncio, "sleep", sleep)
    mock_openalex(monkeypatch, handler)
    model = importlib.import_module("app.ml.apply_bardosova")
    monkeypatch.setattr(model, "load_tokenizer_input", lambda: context)
    stream = events(client.post("/api/networks/search", json={"query": "graph"}))
    assert calls == ["*", "next", "next"]
    assert sleeps == [2]
    wait = next(event for event in stream if event.get("stage") == "waiting")
    assert wait["completed"] == 2
    assert wait["total"] == 3
    assert wait["retry_after"] == 2
    assert wait["reason"] == "new_account"
    assert wait["usage"] == {"requests": 2, "pages": 1, "credits": 10.0, "credits_complete": True}
    result = stream[-1]["network"]
    assert len(result["nodes"]) == 2
    assert result["graph"]["openalex_usage"] == {"requests": 3, "pages": 2, "credits": 20.0, "credits_complete": True}


def test_daily_budget_stops_without_sleep_or_exposing_upstream_text(monkeypatch):
    calls = []

    def handler(request):
        calls.append(request.url.params["cursor"])
        return httpx.Response(429, headers={"Retry-After": "86400", "X-RateLimit-Credits-Used": "0"}, json={"code": "daily_budget_exceeded", "message": "Daily budget exhausted test-key"})

    mock_openalex(monkeypatch, handler)
    response = client.post("/api/networks/search", json={"query": "graph"})
    stream = events(response)
    assert calls == ["*"]
    assert stream[-1]["kind"] == "daily_budget"
    assert stream[-1]["usage"]["requests"] == 1
    assert "test-key" not in response.text
    assert not any(event.get("stage") == "waiting" for event in stream)


def test_retry_limit_does_not_loop_forever(monkeypatch):
    calls = []
    sleeps = []

    async def sleep(seconds):
        sleeps.append(seconds)

    def handler(request):
        calls.append(request.url.params["cursor"])
        return httpx.Response(429, headers={"Retry-After": "1"}, json={"error": "Rate limit exceeded"})

    monkeypatch.setattr(openalex.asyncio, "sleep", sleep)
    mock_openalex(monkeypatch, handler)
    stream = events(client.post("/api/networks/search", json={"query": "graph"}))
    assert len(calls) == openalex.MAX_RATE_LIMIT_RETRIES + 1
    assert sleeps == [1] * openalex.MAX_RATE_LIMIT_RETRIES
    assert stream[-1]["kind"] == "retry_exhausted"


def test_cancel_wait_closes_client_without_retrying(monkeypatch):
    calls = []

    def handler(request):
        calls.append(request.url.params["cursor"])
        return httpx.Response(429, headers={"Retry-After": "300"}, json={"error": "Rate limit exceeded"})

    mock_openalex(monkeypatch, handler)

    async def cancel():
        iterator = openalex.iter_work_pages(openalex.SearchRequest(query="graph"), "test-key")
        wait = await anext(iterator)
        assert isinstance(wait, openalex.OpenAlexWait)
        assert wait.retry_after == 300
        await iterator.aclose()

    asyncio.run(cancel())
    assert calls == ["*"]


def test_similarity_search_stream_and_year_filters(context, monkeypatch):
    data = works_response()
    for work in data["results"][:2]:
        work["abstract_inverted_index"] = {"graph": [0], "network": [1], "learning": [2]}
    def handler(request):
        assert request.url.params["filter"] == "from_publication_date:2020-01-01,to_publication_date:2024-12-31"
        assert "abstract_inverted_index" in request.url.params["select"]
        return httpx.Response(200, json=data)
    mock_openalex(monkeypatch, handler)
    model = importlib.import_module("app.ml.apply_bardosova")
    monkeypatch.setattr(model, "load_tokenizer_input", lambda: context)
    stream = events(client.post("/api/networks/search", json={"query": "graph", "network_type": "similarity", "year_from": 2020, "year_to": 2024, "markov_time": 2.0}))
    assert stream[-1]["type"] == "network"
    network = stream[-1]["network"]
    assert network["directed"] is False
    assert network["graph"]["relation"] == "similarity"
    assert network["graph"]["markov_time"] == 2.0
    assert network["graph"]["missing_abstracts"] == 1
    assert network["links"][0]["weight"] > 0.2


def test_work_details_reconstructs_abstract_and_returns_article_link(monkeypatch):
    def handler(request):
        assert request.url.path == "/works/W123"
        return httpx.Response(200, json={"id": "https://openalex.org/W123", "title": "Example", "doi": "https://doi.org/10.1234/example", "abstract_inverted_index": {"world": [1], "hello": [0]}, "primary_location": {"landing_page_url": "https://example.org/article"}})
    mock_openalex(monkeypatch, handler)
    response = client.get("/api/works/W123")
    assert response.status_code == 200
    assert response.json() == {"title": "Example", "doi": "https://doi.org/10.1234/example", "abstract": "hello world", "landing_page_url": "https://example.org/article"}


def test_work_details_rejects_bad_id_and_reports_missing_data(monkeypatch):
    mock_openalex(monkeypatch, lambda request: httpx.Response(200, json={"id": "https://openalex.org/W123", "primary_location": None}))
    assert client.get("/api/works/bad").status_code == 422
    response = client.get("/api/works/W123")
    assert response.status_code == 200
    assert response.json()["abstract"] is None
    assert response.json()["doi"] is None


def test_network_preserves_author_and_institution_names():
    data = works_response()
    data['results'][0]['authorships'] = [
        {'author': {'display_name': 'Maria Silva'}, 'institutions': [{'display_name': 'Universidade A'}]},
        {'author': {'display_name': 'João'}, 'institutions': [{'display_name': 'Universidade A'}]},
    ]
    result = openalex.build_citation_network(openalex.OpenAlexResponse.model_validate(data), openalex.SearchRequest(query='graph'))
    assert result.nodes[0].model_extra is not None
    assert result.nodes[0].model_extra['authors'] == 'Maria Silva; João'
    assert result.nodes[0].model_extra['institutions'] == 'Universidade A'


def test_citation_network_contains_abstract_if_available():
    data = works_response()
    data['results'][0]['abstract_inverted_index'] = {'world': [1], 'hello': [0]}
    result = openalex.build_citation_network(openalex.OpenAlexResponse.model_validate(data), openalex.SearchRequest(query='graph'))
    assert result.nodes[0].model_extra is not None
    assert result.nodes[0].model_extra['abstract'] == 'hello world'
    assert result.nodes[1].model_extra is not None
    assert result.nodes[1].model_extra['abstract'] is None


def test_citing_author_collects_batches_deduplicates_and_applies_citing_filters(context, monkeypatch):
    requests = []
    def handler(request):
        params = request.url.params
        filters = params['filter']
        requests.append((filters, params['cursor']))
        if filters == 'authorships.author.id:A123':
            start = 0 if params['cursor'] == '*' else 100
            end = min(start + 100, 101)
            return httpx.Response(200, headers={'X-RateLimit-Credits-Used':'1'}, json={
                'meta': {'count': 101, 'next_cursor': 'next' if end < 101 else None},
                'results': [{'id': f'https://openalex.org/W{i}'} for i in range(start, end)]})
        assert filters.startswith('from_publication_date:2020-01-01,to_publication_date:2024-12-31,cites:')
        assert params.get('search.title_and_abstract') == 'graph'
        batch = filters.split('cites:')[1].split('|')
        if len(batch) == 100:
            works = [{'id':'https://openalex.org/W301','title':'Graph one','referenced_works':['https://openalex.org/W302']}, {'id':'https://openalex.org/W302','title':'Graph two','referenced_works':['https://openalex.org/W301']}]
        else:
            assert batch == ['W100']
            works = [{'id':'https://openalex.org/W302','title':'Graph two','referenced_works':['https://openalex.org/W301']}, {'id':'https://openalex.org/W303','title':'Isolated'}]
        return httpx.Response(200, headers={'X-RateLimit-Credits-Used':'1'}, json={'meta': {'count':2,'next_cursor':None}, 'results':works})
    mock_openalex(monkeypatch, handler)
    model = importlib.import_module('app.ml.apply_bardosova')
    monkeypatch.setattr(model, 'load_tokenizer_input', lambda: context)
    stream = events(client.post('/api/networks/search', json={'cited_author_id':'A123','query':'graph','year_from':2020,'year_to':2024}))
    assert len(requests) == 4
    assert any(e.get('stage') == 'collecting_author' for e in stream)
    assert any(e.get('stage') == 'collecting_citers' and e['completed'] == 3 for e in stream)
    result = stream[-1]['network']
    assert result['graph']['search_scope'] == 'citing_author'
    assert result['graph']['cited_author_work_count'] == 101
    assert result['graph']['total_results'] == 3
    assert result['graph']['isolated_papers'] == 1
    assert result['graph']['openalex_usage']['requests'] == 4
    assert result['graph']['openalex_usage']['credits'] == 4
    assert len(result['nodes']) == 2


def test_citing_author_incomplete_batch_fails_without_partial_result(monkeypatch):
    def handler(request):
        if request.url.params['filter'] == 'authorships.author.id:A123':
            return httpx.Response(200, json={'meta': {'count': 1, 'next_cursor': None}, 'results': [{'id':'https://openalex.org/W1'}]})
        return httpx.Response(200, json={'meta': {'count': 2, 'next_cursor': None}, 'results': [{'id':'https://openalex.org/W2'}]})
    mock_openalex(monkeypatch, handler)
    stream = events(client.post('/api/networks/search', json={'cited_author_id':'A123'}))
    assert stream[-1]['status'] == 502
    assert not any(event['type'] == 'network' for event in stream)


def test_citing_author_can_build_similarity_network(context, monkeypatch):
    def handler(request):
        if request.url.params['filter'] == 'authorships.author.id:A123':
            return httpx.Response(200, json={'meta': {'count': 1, 'next_cursor': None}, 'results': [{'id':'https://openalex.org/W1'}]})
        assert request.url.params['filter'] == 'cites:W1'
        works = [{'id':f'https://openalex.org/W{i}', 'title':'Graph networks', 'abstract_inverted_index':{'graph':[0], 'networks':[1]}} for i in (2, 3)]
        return httpx.Response(200, json={'meta': {'count': 2, 'next_cursor': None}, 'results': works})
    mock_openalex(monkeypatch, handler)
    model = importlib.import_module('app.ml.apply_bardosova')
    monkeypatch.setattr(model, 'load_tokenizer_input', lambda: context)
    stream = events(client.post('/api/networks/search', json={'cited_author_id':'A123', 'network_type':'similarity'}))
    result = stream[-1]['network']
    assert result['graph']['relation'] == 'similarity'
    assert result['graph']['cited_author_work_count'] == 1
    assert result['graph']['total_results'] == 2
    assert result['links'][0]['weight'] > 0.9


def test_multiple_cited_authors_use_union_and_deduplicate_works(context, monkeypatch):
    requests = []
    def handler(request):
        filters = request.url.params['filter']
        requests.append(filters)
        if filters == 'authorships.author.id:A123|A456':
            return httpx.Response(200, json={'meta': {'count': 2, 'next_cursor': None}, 'results': [
                {'id': 'https://openalex.org/W1'}, {'id': 'https://openalex.org/W2'}, {'id': 'https://openalex.org/W2'},
            ]})
        assert filters == 'cites:W1|W2'
        works = [{'id':'https://openalex.org/W3', 'title':'Graph networks', 'referenced_works':['https://openalex.org/W4']},
                 {'id':'https://openalex.org/W4', 'title':'Graph models', 'referenced_works':['https://openalex.org/W3']}]
        return httpx.Response(200, json={'meta': {'count': 2, 'next_cursor': None}, 'results':works})
    mock_openalex(monkeypatch, handler)
    model = importlib.import_module('app.ml.apply_bardosova')
    monkeypatch.setattr(model, 'load_tokenizer_input', lambda: context)
    stream = events(client.post('/api/networks/search', json={'cited_author_ids':['A123','https://openalex.org/A456','A123']}))
    result = stream[-1]['network']
    assert requests == ['authorships.author.id:A123|A456', 'cites:W1|W2']
    assert result['graph']['search_scope'] == 'citing_author'
    assert result['graph']['cited_author_work_count'] == 2
    assert result['graph']['total_results'] == 2
    assert result['graph']['search_filters']['cited_author_ids'] == ['A123', 'https://openalex.org/A456', 'A123']


def test_multiple_cited_author_validation():
    for body in ({'cited_author_ids':[]}, {'cited_author_ids':['A123', 'I456']},
                 {'cited_author_id':'A123','cited_author_ids':['A456']}, {'cited_author_ids':['A1'] * 101}):
        assert client.post('/api/networks/search', json=body).status_code == 422
