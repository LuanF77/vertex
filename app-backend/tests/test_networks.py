import importlib

from fastapi.testclient import TestClient
import pytest

from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def tokenizer(context, monkeypatch):
    module = importlib.import_module("app.ml.apply_bardosova")
    monkeypatch.setattr(module, "load_tokenizer_input", lambda: context)


def sample_network():
    return {
        "directed": False,
        "graph": {"query": "science", "metadata": {"source": "test"}},
        "nodes": [
            {"id": f"paper-{index}", "title": "quantum particle" if index % 2 == 0 else "cancer protein"}
            for index in range(6)
        ],
        "links": [
            {"source": f"paper-{source}", "target": f"paper-{target}", "weight": 2.5}
            for source, target in [(0, 2), (2, 4), (4, 0), (1, 3), (3, 5), (5, 1)]
        ],
    }


def test_cluster_returns_native_json_with_ids_attributes_and_no_files(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    network = sample_network()
    response = client.post("/api/networks/cluster", json={
        "network": network, "weights": "weight", "use_major_component": False,
    })
    assert response.status_code == 200
    result = response.json()
    assert result["directed"] is False
    assert result["graph"] == {**network["graph"], "markov_time": 1.0}
    def undirected_links(links):
        return [(sorted([link["source"], link["target"]]), link["weight"]) for link in links]

    assert undirected_links(result["links"]) == undirected_links(network["links"])
    assert [node["id"] for node in result["nodes"]] == [node["id"] for node in network["nodes"]]
    assert [node["ClusterIndex"] for node in result["nodes"]] == [0, 1, 0, 1, 0, 1]
    assert result["nodes"][0]["ClusterName"].startswith("A - quantum particle")
    assert list(tmp_path.iterdir()) == []


def test_largest_component_preserves_original_ids_and_direction():
    response = client.post("/api/networks/cluster", json={"use_major_component": True, "network": {
        "directed": True,
        "nodes": [{"id": "isolated"}, {"id": 42, "title": "neural network"}, {"id": "paper", "title": "neural network"}],
        "links": [{"source": 42, "target": "paper", "strength": 5}],
    }})
    assert response.status_code == 200
    result = response.json()
    assert result["directed"] is True
    assert [node["id"] for node in result["nodes"]] == [42, "paper"]
    assert result["links"] == [{"source": 42, "target": "paper", "strength": 5}]


def test_network_without_edges_returns_actionable_error():
    response = client.post("/api/networks/cluster", json={
        "network": {"nodes": [{"id": 0}, {"id": 1}], "links": []},
        "use_major_component": False,
    })
    assert response.status_code == 422
    assert "não possui nós conectados" in response.json()["detail"]


def test_isolates_are_removed_before_clustering_and_all_connected_components_remain(monkeypatch):
    network = sample_network()
    network["nodes"].insert(1, {"id": "isolated"})
    network["nodes"].append({"id": "another-isolated"})
    network["directed"] = True
    main = importlib.import_module("app.main")
    original_model = main.apply_bardosova

    def check_input(graph, **kwargs):
        assert graph.vcount() == 6
        assert min(graph.degree(mode="all")) > 0
        assert len(graph.connected_components(mode="weak")) == 2
        assert kwargs["use_major_component"] is False
        return original_model(graph, **kwargs)

    monkeypatch.setattr(main, "apply_bardosova", check_input)
    response = client.post("/api/networks/cluster", json={"network": network, "weights": "weight", "use_major_component": False})
    assert response.status_code == 200
    result = response.json()
    assert [node["id"] for node in result["nodes"]] == [f"paper-{i}" for i in range(6)]
    assert result["links"] == network["links"]
    assert result["graph"] == {**network["graph"], "markov_time": 1.0}
    assert result["directed"] is True


def test_default_keeps_largest_weak_component_with_all_its_clusters():
    network = sample_network()
    network["directed"] = True
    network["links"].append({"source": "paper-4", "target": "paper-5", "weight": 0.05})
    network["nodes"] = [{"id": "isolated"}, {"id": "small-a"}, {"id": "small-b"}] + network["nodes"]
    network["links"].insert(0, {"source": "small-a", "target": "small-b", "weight": 2.5})
    response = client.post("/api/networks/cluster", json={"network": network, "weights": "weight"})
    assert response.status_code == 200
    result = response.json()
    assert [node["id"] for node in result["nodes"]] == [f"paper-{i}" for i in range(6)]
    assert result["links"] == network["links"][1:]
    assert result["directed"] is True
    assert result["graph"] == {**network["graph"], "markov_time": 1.0}
    assert [node["ClusterIndex"] for node in result["nodes"]] == [0, 1, 0, 1, 0, 1]


@pytest.mark.parametrize("network", [
    {"nodes": [], "links": []},
    {"nodes": [{"id": "a"}, {"id": "a"}], "links": []},
    {"nodes": [{"id": 1}, {"id": "1"}], "links": []},
    {"nodes": [{"id": True}], "links": []},
    {"nodes": [{"id": "a", "title": 123}], "links": []},
    {"nodes": [{"id": "a"}], "links": [{"source": "a", "target": "missing"}]},
])
def test_invalid_networks_return_422(network):
    assert client.post("/api/networks/cluster", json={"network": network}).status_code == 422


def test_invalid_weight_and_unsupported_output_path_return_422():
    network = sample_network()
    network["links"][0]["weight"] = -1
    assert client.post("/api/networks/cluster", json={"network": network, "weights": "weight"}).status_code == 422
    assert client.post("/api/networks/cluster", json={"network": sample_network(), "output_path": "network.xnet"}).status_code == 422


def test_unavailable_model_returns_actionable_503(monkeypatch):
    module = importlib.import_module("app.ml.apply_bardosova")

    def unavailable():
        raise RuntimeError("Recursos NLTK ausentes")

    monkeypatch.setattr(module, "load_tokenizer_input", unavailable)
    response = client.post("/api/networks/cluster", json={"network": sample_network()})
    assert response.status_code == 503
    assert "NLTK" in response.json()["detail"]


def test_cluster_is_documented_and_uses_post():
    schema = client.get("/openapi.json").json()
    assert "post" in schema["paths"]["/api/networks/cluster"]
    assert client.get("/api/networks/cluster").status_code == 405


def test_cluster_accepts_and_records_markov_time():
    network = sample_network()
    response = client.post("/api/networks/cluster", json={"network": network, "markov_time": 2.5})
    assert response.status_code == 200
    assert response.json()["graph"]["markov_time"] == 2.5


@pytest.mark.parametrize("value", [0, -1, 101, True, "2"])
def test_cluster_rejects_invalid_markov_time(value):
    assert client.post("/api/networks/cluster", json={"network": sample_network(), "markov_time": value}).status_code == 422
