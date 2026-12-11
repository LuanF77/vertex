"""Métricas da rede já coletada; não consulta APIs externas."""
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict
from .networks import NetworkData, network_to_graph


class AnalysisRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    network: NetworkData


def analyze_network(request: AnalysisRequest) -> dict:
    graph = network_to_graph(request.network)
    if graph.vcount() > 2000:
        raise HTTPException(422, "A análise de intermediação aceita até 2.000 nós. Para redes maiores, restrinja a pesquisa.")
    # Count paths ignoring edge direction and weights: bibliographic associations,
    # not probabilities or distances. Collapse parallel links for stability.
    simple = graph.as_undirected().simplify()
    bridges = simple.betweenness(directed=False)
    degrees = simple.degree()
    return {"nodes": [{"id": graph.vs[i]["id"], "degree": degrees[i], "betweenness": bridges[i]} for i in range(graph.vcount())],
            "method": "Grafo não direcionado, sem pesos; intermediação não normalizada."}
