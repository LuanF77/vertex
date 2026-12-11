"""Rede lexical de títulos e resumos, com TF-IDF e cosseno."""

from collections import Counter, defaultdict
from html import unescape
import math
import re

from fastapi import HTTPException

from .networks import NetworkData, NetworkLink
from .openalex import OpenAlexResponse, SearchRequest, build_citation_network

MAX_SIMILARITY_PAPERS = 2000
MIN_SIMILARITY = 0.20
MAX_NEIGHBORS = 10


def abstract_text(index: dict[str, list[int]] | None) -> str:
    if not index:
        return ""
    # Sort the positions rather than allocating an array based on untrusted indices.
    words = sorted((position, word) for word, positions in index.items() for position in positions if position >= 0)
    text = unescape(re.sub(r"<[^>]*>", " ", " ".join(word for _, word in words)))
    if re.search(r"\b(?:no abstract available|abstract not available|an abstract is not available)\b", text, re.I):
        return ""
    return text.strip()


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
