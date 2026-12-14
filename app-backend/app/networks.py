"""Contrato JSON e conversão em memória entre a API e o igraph."""

import igraph as ig
from pydantic import BaseModel, ConfigDict, Field, JsonValue, StrictInt, StrictStr

NodeId = StrictInt | StrictStr


class NetworkNode(BaseModel):
    model_config = ConfigDict(extra="allow", allow_inf_nan=False)

    id: NodeId
    title: str | None = None


class NetworkLink(BaseModel):
    model_config = ConfigDict(extra="allow", allow_inf_nan=False)

    source: NodeId
    target: NodeId


class NetworkData(BaseModel):
    model_config = ConfigDict(extra="forbid")

    directed: bool = False
    multigraph: bool = False
    graph: dict[str, JsonValue] = Field(default_factory=dict)
    nodes: list[NetworkNode] = Field(min_length=1)
    links: list[NetworkLink]


class ClusterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    network: NetworkData
    weights: str | None = None
    use_major_component: bool = True
    markov_time: float = Field(default=1.0, ge=0.01, le=100, allow_inf_nan=False, strict=True)


def network_to_graph(network: NetworkData) -> ig.Graph:
    ids = [node.id for node in network.nodes]
    if len({str(node_id) for node_id in ids}) != len(ids):
        raise ValueError("Os identificadores dos nós devem ser únicos.")
    indices = {node_id: index for index, node_id in enumerate(ids)}
    edges = []
    for link in network.links:
        if link.source not in indices or link.target not in indices:
            raise ValueError("Toda aresta deve apontar para nós existentes na rede.")
        edges.append((indices[link.source], indices[link.target]))

    nodes = [node.model_dump() for node in network.nodes]
    links = [link.model_dump(exclude={"source", "target"}) for link in network.links]
    vertex_names = {name for node in nodes for name in node}
    edge_names = {name for link in links for name in link}
    graph = ig.Graph(
        n=len(nodes), edges=edges, directed=network.directed,
        vertex_attrs={name: [node.get(name) for node in nodes] for name in vertex_names},
        edge_attrs={name: [link.get(name) for link in links] for name in edge_names},
    )
    for name, value in network.graph.items():
        graph[name] = value
    return graph


def graph_to_network(network: ig.Graph) -> NetworkData:
    """Mantém os identificadores externos após a seleção de componentes."""
    ids = network.vs["id"]
    return NetworkData(
        directed=network.is_directed(),
        multigraph=any(network.is_multiple()),
        graph={name: network[name] for name in network.attributes()},
        nodes=[NetworkNode.model_validate(vertex.attributes()) for vertex in network.vs],
        links=[
            NetworkLink.model_validate({
                **edge.attributes(), "source": ids[edge.source], "target": ids[edge.target],
            })
            for edge in network.es
        ],
    )
