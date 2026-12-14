"""Comunidades Infomap e rotulagem por diferença de frequência de termos."""

from collections import Counter
from collections.abc import Sequence
import logging
import math
from string import ascii_uppercase
from typing import Literal

import igraph as ig
from infomap import Infomap, Options

from .word_lemmatizer import (
    TokenizerContext,
    tokenize_string,
    tokenizer_input as load_tokenizer_input,
)

logger = logging.getLogger(__name__)


def infomap_apply(
    network: ig.Graph,
    weights: str | None = None,
    *,
    seed: int = 123,
    num_trials: int = 100,
    markov_time: float = 1.0,
    flow: Literal["directed","undirected"]="undirected",
) -> list[list[str]]:
    """Retorna as comunidades por nível, na ordem dos vértices do igraph.

    O fluxo permanece não direcionado, como no modelo original. Pesos zero
    são ignorados na detecção e pesos negativos ou não finitos são rejeitados.
    """
    if (
        isinstance(seed, bool)
        or not isinstance(seed, int)
        or not 1 <= seed <= 2**32 - 1
    ):
        raise ValueError("seed deve ser um inteiro entre 1 e 2**32 - 1.")
    if isinstance(num_trials, bool) or not isinstance(num_trials, int) or num_trials < 1:
        raise ValueError("num_trials deve ser um inteiro positivo.")
    if isinstance(markov_time, bool) or not isinstance(markov_time, (int, float)) or not math.isfinite(markov_time) or not 0.01 <= markov_time <= 100:
        raise ValueError("markov_time deve estar entre 0,01 e 100.")
    if weights is not None and weights not in network.es.attribute_names():
        raise ValueError(f"Atributo de peso inexistente: {weights}.")
    if network.vcount() == 0:
        return []

    has_edges = False
    for edge in network.es:
        raw_weight = edge[weights] if weights is not None else 1.0
        try:
            weight = float(raw_weight)
        except (TypeError, ValueError) as error:
            raise ValueError(f"Peso inválido na aresta {edge.index}.") from error
        if isinstance(raw_weight, bool) or not math.isfinite(weight) or weight < 0:
            raise ValueError(
                f"Peso inválido na aresta {edge.index}: "
                "use um número finito e não negativo."
            )
        if weight > 0:
            has_edges = True

    if not has_edges:
        return [[str(index + 1) for index in range(network.vcount())]]

    detector = Infomap(
        options=Options(
            seed=seed,
            num_trials=num_trials,
            markov_time=markov_time,
            flow_model=flow,
            silent=True,
        )
    )
    for index in range(network.vcount()):
        detector.add_node(index)
    for edge in network.es:
        weight = float(edge[weights]) if weights else 1.0
        if weight > 0:
            detector.add_link(edge.source, edge.target, weight)

    modules = detector.run().multilevel_modules()
    if set(modules) != set(range(network.vcount())):
        raise RuntimeError("O Infomap não retornou comunidades para todos os vértices.")
    paths = [modules[index] for index in range(network.vcount())]
    level_count = max(len(path) for path in paths)
    return [
        [":".join(str(module) for module in path[:level + 1]) for path in paths]
        for level in range(level_count)
    ]


def convert_membership_to_indices(membership_vector: Sequence[str]) -> list[int]:
    indices = {
        group: index for index, group in enumerate(sorted(set(membership_vector)))
    }
    return [indices[group] for group in membership_vector]


def _token_importance(
    cluster_frequency: Counter[str],
    corpus_frequency: Counter[str],
    cluster_size: int,
    corpus_size: int,
) -> dict[str, float]:
    outside_size = corpus_size - cluster_size
    return {
        token: count / cluster_size
        - (corpus_frequency[token] - count) / (outside_size or 1)
        for token, count in cluster_frequency.items()
    }


def _select_keywords(importance: dict[str, float], count: int) -> list[str]:
    # Alphabetical tie-breaking makes names independent of set iteration order.
    remaining = sorted(importance, key=lambda token: (-importance[token], token))
    while remaining:
        candidates = remaining[:count]
        redundant = {
            token
            for token in candidates
            if any(
                other.startswith(token + " ") or other.endswith(" " + token)
                for other in candidates
            )
        }
        if not redundant:
            return candidates
        remaining = [token for token in remaining if token not in redundant]
    return []


def apply_bardosova(
    network: ig.Graph,
    *,
    maximum_token_size: int = 3,
    keywords_per_cluster: int = 10,
    max_cluster_name_length: int = 150,
    use_major_component: bool = True,
    remove_stop_words: bool = True,
    weights: str | None = None,
    seed: int = 123,
    num_trials: int = 100,
    markov_time: float = 1.0,
    tokenizer_input: TokenizerContext | None = None,
) -> ig.Graph:
    """Retorna uma cópia da rede com ClusterIndex e ClusterName nos vértices.

    Usa títulos, até trigramas, o maior componente fraco e dez palavras-chave
    por comunidade por padrão. O processamento ocorre inteiramente em memória.
    """
    if not isinstance(network, ig.Graph):
        raise TypeError("network deve ser um igraph.Graph.")
    for name, value in {
        "maximum_token_size": maximum_token_size,
        "keywords_per_cluster": keywords_per_cluster,
        "max_cluster_name_length": max_cluster_name_length,
    }.items():
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError(f"{name} deve ser um inteiro positivo.")

    if use_major_component and network.vcount():
        result = network.connected_components(mode="weak").giant()
    else:
        result = network.copy()
    cluster_indices = [0] * result.vcount()
    cluster_names = [""] * result.vcount()
    levels = infomap_apply(result, weights, seed=seed, num_trials=num_trials, markov_time=markov_time)
    if result.vcount():
        if "title" not in result.vs.attribute_names():
            raise ValueError("A rede deve conter o atributo de vértice 'title'.")
        logger.info("Rotulando %d vértices e %d arestas.", result.vcount(), result.ecount())
        context = (
            tokenizer_input if tokenizer_input is not None else load_tokenizer_input()
        )
        document_tokens = [
            set().union(
                *tokenize_string(
                    vertex["title"], maximum_token_size, context, remove_stop_words
                )
            )
            for vertex in result.vs
        ]
        communities = convert_membership_to_indices(levels[0])
        grouped_vertices: dict[int, list[int]] = {}
        for vertex_index, community in enumerate(communities):
            grouped_vertices.setdefault(community, []).append(vertex_index)
        clusters = sorted(
            grouped_vertices.values(),
            key=lambda vertices: (-len(vertices), vertices[0]),
        )

        frequencies = []
        corpus_frequency: Counter[str] = Counter()
        for cluster in clusters:
            frequency = Counter(
                token
                for vertex_index in cluster
                for token in document_tokens[vertex_index]
            )
            frequencies.append(frequency)
            corpus_frequency.update(frequency)

        for cluster_index, cluster in enumerate(clusters):
            importance = _token_importance(
                frequencies[cluster_index], corpus_frequency,
                len(cluster), result.vcount(),
            )
            keywords = _select_keywords(importance, keywords_per_cluster)
            prefix = (
                ascii_uppercase[cluster_index]
                if cluster_index < len(ascii_uppercase)
                else f"{{{cluster_index}}}"
            )
            name = prefix + (" - " + ", ".join(keywords) if keywords else "")
            if len(name) > max_cluster_name_length:
                suffix = "." * min(3, max_cluster_name_length)
                name = name[:max_cluster_name_length - len(suffix)] + suffix
            for vertex_index in cluster:
                cluster_indices[vertex_index] = cluster_index
                cluster_names[vertex_index] = name
        logger.info("Rotulagem concluída com %d comunidades.", len(clusters))

    result.vs["ClusterIndex"] = cluster_indices
    result.vs["ClusterName"] = cluster_names
    return result


class ApplyBardosova:
    """Nomes de entrada mantidos; a aplicação agora retorna o grafo anotado."""

    infomapApply = staticmethod(infomap_apply)
    convert_membership_to_indices = staticmethod(convert_membership_to_indices)
    apply_bardosova = staticmethod(apply_bardosova)
