"""Rede lexical de títulos e resumos, com TF-IDF e cosseno."""

from collections import Counter, defaultdict
from functools import lru_cache
import importlib
import math
import re

from fastapi import HTTPException

from .abstracts import abstract_text
from .networks import NetworkData, NetworkLink
from .openalex import OpenAlexResponse, SearchRequest, build_citation_network

MAX_SIMILARITY_PAPERS = 2000
MIN_SIMILARITY = 0.20
MAX_NEIGHBORS = 10


def build_similarity_network(response: OpenAlexResponse, search: SearchRequest) -> NetworkData:
    if len(response.results) > MAX_SIMILARITY_PAPERS:
        raise HTTPException(422, f"A rede de similaridade aceita até {MAX_SIMILARITY_PAPERS} artigos. Restrinja a busca com filtros.")
    network = build_citation_network(response, search)
    works = list({work.id: work for work in reversed(response.results)}.values())[::-1]
    # Only articles with an abstract participate, as in the supplied notebook.
    documents = []
    for work in works:
        abstract = abstract_text(work.abstract_inverted_index)
        text = f"{work.title or ''} {abstract}" if abstract else ""
        documents.append(Counter(re.findall(r"\b[^\W\d_]{2,}\b", text.lower())))
    if search.similarity_method == "specter":
        return build_semantic_network(network, works, documents)
    document_frequency = Counter(term for doc in documents for term in doc)
    vectors: list[dict[str, float]] = []
    postings: dict[str, list[tuple[int, float]]] = defaultdict(list)
    for i, doc in enumerate(documents):
        weights = {term: (1 + math.log(count)) * (1 + math.log((1 + len(documents)) / (1 + document_frequency[term]))) for term, count in doc.items()}
        norm = math.sqrt(sum(value * value for value in weights.values()))
        vector = {term: value / norm for term, value in weights.items()} if norm else {}
        vectors.append(vector)
        for term, weight in vector.items():
            postings[term].append((i, weight))
    pairs: dict[tuple[int, int], float] = {}
    for i, vector in enumerate(vectors):
        scores: dict[int, float] = defaultdict(float)
        for term, weight in vector.items():
            for j, other_weight in postings[term]:
                if i != j:
                    scores[j] += weight * other_weight
        for j, score in sorted(scores.items(), key=lambda item: (-item[1], item[0]))[:MAX_NEIGHBORS]:
            if score >= MIN_SIMILARITY:
                pairs[min(i, j), max(i, j)] = score
    network.directed = False
    network.links = [NetworkLink.model_validate({"source": works[i].id, "target": works[j].id, "weight": round(score, 6)}) for (i, j), score in sorted(pairs.items())]
    connected = {node_id for link in network.links for node_id in (link.source, link.target)}
    network.graph.update({"relation": "similarity", "similarity_method": "tf-idf cosine", "similarity_threshold": MIN_SIMILARITY,
                          "similarity_max_neighbors": MAX_NEIGHBORS, "missing_abstracts": sum(not doc for doc in documents),
                          "isolated_papers": len(works) - len(connected)})
    return network


@lru_cache(maxsize=1)
def load_specter():
    try:
        module = importlib.import_module("sentence_transformers")
        return module.SentenceTransformer("sentence-transformers/allenai-specter", device="cpu", revision="2c68eeca61259b2dd70c3f2628219f925df7031a")
    except Exception as error:
        raise HTTPException(503, "Modelo SPECTER indisponível. Instale o extra semantic e verifique o download do modelo.") from error


def build_semantic_network(network, works, documents):
    available = [i for i, doc in enumerate(documents) if doc]
    if len(available) < 2:
        raise HTTPException(422, "São necessários pelo menos dois artigos com resumo para calcular similaridade.")
    model = load_specter()
    texts = [f"{works[i].title or ''}{model.tokenizer.sep_token}{abstract_text(works[i].abstract_inverted_index)}" for i in available]
    vectors = model.encode(texts, batch_size=16, convert_to_numpy=True, normalize_embeddings=True, show_progress_bar=False)
    pairs = {}
    threshold = 0.7
    for local_i, vector in enumerate(vectors):
        scores = vectors @ vector
        neighbors = sorted((j for j in range(len(available)) if j != local_i and float(scores[j]) >= threshold), key=lambda j: (-float(scores[j]), j))[:MAX_NEIGHBORS]
        for local_j in neighbors:
            i, j = sorted((available[local_i], available[local_j]))
            pairs[i, j] = float(scores[local_j])
    network.directed = False
    network.links = [NetworkLink.model_validate({"source": works[i].id, "target": works[j].id, "weight": round(score, 6)}) for (i, j), score in sorted(pairs.items())]
    connected = {node_id for link in network.links for node_id in (link.source, link.target)}
    network.graph.update({"relation":"similarity", "similarity_method":"sentence-transformers/allenai-specter", "similarity_revision":"2c68eeca61259b2dd70c3f2628219f925df7031a", "similarity_threshold":threshold, "similarity_max_neighbors":MAX_NEIGHBORS, "missing_abstracts":len(works)-len(available), "isolated_papers":len(works)-len(connected)})
    return network
