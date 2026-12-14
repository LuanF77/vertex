import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.openalex import OpenAlexMeta, OpenAlexResponse, OpenAlexWork, SearchRequest
from app.similarity import abstract_text, build_similarity_network


def work(number, title, words=None):
    return OpenAlexWork(id=f"https://openalex.org/W{number}", title=title, abstract_inverted_index=words)


def test_similarity_uses_abstracts_and_returns_weighted_undirected_edges():
    results = [work(1, "Magnetic resonance", {"magnetic": [0], "resonance": [1], "spectroscopy": [2]}),
               work(2, "Magnetic resonance", {"magnetic": [0], "resonance": [1], "spectroscopy": [2]}),
               work(3, "No abstract")]
    response = OpenAlexResponse(meta=OpenAlexMeta(count=3, next_cursor=None), results=results)
    network = build_similarity_network(response, SearchRequest(query="magnetic", network_type="similarity"))
    assert not network.directed
    assert len(network.links) == 1
    assert network.links[0].model_extra is not None
    assert network.links[0].model_extra["weight"] == pytest.approx(1)
    assert network.graph["missing_abstracts"] == 1
    assert network.graph["isolated_papers"] == 1
    assert network.graph["relation"] == "similarity"


def test_abstract_reconstruction_and_invalid_abstract():
    assert abstract_text({"world": [1], "hello": [0]}) == "hello world"
    assert abstract_text({"abstract": [1], "no": [0], "available": [2]}) == ""


def test_dates_and_search_validation():
    with pytest.raises(ValidationError):
        SearchRequest(network_type="similarity")
    with pytest.raises(ValidationError):
        SearchRequest(query="test", year_from=2025, year_to=2020)


def test_empty_search_fails():
    with pytest.raises(HTTPException):
        build_similarity_network(OpenAlexResponse(meta=OpenAlexMeta(count=0, next_cursor=None), results=[]), SearchRequest(query="test", network_type="similarity"))
