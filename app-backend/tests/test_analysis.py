from app.analysis import AnalysisRequest, analyze_network
from app.networks import NetworkData


def test_betweenness_identifies_bridge_and_preserves_ids():
    network = NetworkData.model_validate({"nodes": [{"id": "a"}, {"id": "b"}, {"id": "c"}], "links": [{"source": "a", "target": "b"}, {"source": "b", "target": "c"}]})
    metrics = {node['id']: node for node in analyze_network(AnalysisRequest(network=network))["nodes"]}
    assert metrics["b"]["betweenness"] == 1
    assert metrics["a"]["betweenness"] == 0
    assert metrics["b"]["degree"] == 2
