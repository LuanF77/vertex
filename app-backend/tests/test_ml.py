from collections import Counter
import importlib
from types import SimpleNamespace

import igraph as ig
import pytest

from app.ml.apply_bardosova import (
    ApplyBardosova,
    _select_keywords,
    _token_importance,
    apply_bardosova,
    convert_membership_to_indices,
    infomap_apply,
)
from app.ml.treatments import Treat, treat_abstract, treat_title
from app.ml.word_lemmatizer import WordLemmatizer, get_wordnet_pos, tokenize_string, tokenizer_input

model = importlib.import_module("app.ml.apply_bardosova")
lemmatizer_module = importlib.import_module("app.ml.word_lemmatizer")


def two_communities():
    # The interleaved vertex order catches misalignment between Infomap IDs and igraph IDs.
    graph = ig.Graph(n=6, edges=[(0, 2), (2, 4), (4, 0), (1, 3), (3, 5), (5, 1)])
    graph.vs["id"] = [f"paper-{index}" for index in range(6)]
    graph.vs["title"] = ["quantum particle" if index % 2 == 0 else "cancer protein" for index in range(6)]
    return graph


def test_tokenization_filters_lemmas_replacements_and_document_ngrams(context):
    tokens = tokenize_string("The networks and mice :: 2024 study with AI.", 3, context)
    assert tokens == [
        {"network", "mouse", "artificial intelligence"},
        {"network mouse", "mouse artificial intelligence"},
        {"network mouse artificial intelligence"},
    ]
    assert "the" in tokenize_string("The networks study", 1, context, False)[0]
    assert "study" not in tokenize_string("The networks study", 1, context, False)[0]
    assert tokenize_string("network network", 1, context) == [{"network"}]
    assert tokenize_string(None, 3, context) == [set(), set(), set()]


@pytest.mark.parametrize("tag, expected", [("JJ", "a"), ("VBD", "v"), ("NNS", "n"), ("RB", "r"), ("DT", ""), ("", "")])
def test_wordnet_tags(tag, expected):
    assert get_wordnet_pos(tag) == expected


def test_manual_files_use_the_provided_directory_and_validate_entries(tmp_path, monkeypatch):
    (tmp_path / "ignoreSet.txt").write_text("Study\n\nwith\n", encoding="utf-8")
    dictionary = tmp_path / "replaceDictionary.txt"
    dictionary.write_text("AI\tArtificial Intelligence\n", encoding="utf-8")
    monkeypatch.setattr(lemmatizer_module, "stopwords", SimpleNamespace(words=lambda language: ["the"]))
    monkeypatch.setattr(lemmatizer_module, "sent_tokenize", lambda text: [text])
    monkeypatch.setattr(lemmatizer_module.nltk, "pos_tag", lambda words: [])
    monkeypatch.setattr(lemmatizer_module, "WordNetLemmatizer", lambda: SimpleNamespace(lemmatize=lambda word: word))
    loaded = tokenizer_input(tmp_path)
    assert loaded["replaceDictionary"] == {"ai": "artificial intelligence"}
    assert loaded["ignoreSet"] == {"study", "with"}
    dictionary.write_text("missing separator", encoding="utf-8")
    with pytest.raises(ValueError, match="linha 1"):
        tokenizer_input(tmp_path)


def test_missing_nltk_resources_report_the_setup_command(tmp_path, monkeypatch):
    (tmp_path / "ignoreSet.txt").write_text("", encoding="utf-8")
    (tmp_path / "replaceDictionary.txt").write_text("", encoding="utf-8")

    def missing_resource(language):
        raise LookupError("stopwords unavailable")

    monkeypatch.setattr(lemmatizer_module, "stopwords", SimpleNamespace(words=missing_resource))
    with pytest.raises(RuntimeError, match="nltk.downloader"):
        tokenizer_input(tmp_path)


def test_infomap_memberships_follow_vertex_indices_and_repeat_with_seed():
    graph = two_communities()
    first = infomap_apply(graph, seed=123, num_trials=3)
    assert first == infomap_apply(graph, seed=123, num_trials=3)
    membership = first[0]
    assert membership[0] == membership[2] == membership[4]
    assert membership[1] == membership[3] == membership[5]
    assert membership[0] != membership[1]
    assert convert_membership_to_indices(["2", "1", "2"]) == [1, 0, 1]


def test_weighted_links_are_added_once_and_zero_weights_are_skipped(monkeypatch):
    added = []

    class Detector:
        def __init__(self, **kwargs):
            pass

        def add_node(self, index):
            pass

        def add_link(self, source, target, weight):
            added.append((source, target, weight))

        def run(self):
            return SimpleNamespace(multilevel_modules=lambda: {2: (2,), 0: (1,), 1: (1,)})

    monkeypatch.setattr(model, "Infomap", Detector)
    graph = ig.Graph(n=3, edges=[(0, 1), (1, 2)])
    graph.es["weight"] = [2.5, 0]
    assert infomap_apply(graph, "weight") == [["1", "1", "2"]]
    assert added == [(0, 1, 2.5)]


@pytest.mark.parametrize("weight", [-1, float("nan"), float("inf"), None, True, "invalid"])
def test_invalid_weights_are_rejected_before_native_infomap(weight):
    graph = ig.Graph(n=2, edges=[(0, 1)])
    graph.es["weight"] = [weight]
    with pytest.raises(ValueError, match="Peso inválido"):
        infomap_apply(graph, "weight")


def test_empty_networks_and_isolated_nodes(context):
    empty = apply_bardosova(ig.Graph(), tokenizer_input=context)
    assert empty.vs["ClusterName"] == []
    assert empty.vs["ClusterIndex"] == []
    graph = ig.Graph(n=3)
    graph.vs["title"] = [None, "", ""]
    result = apply_bardosova(graph, use_major_component=False, tokenizer_input=context)
    assert result.vs["ClusterIndex"] == [0, 1, 2]
    assert result.vs["ClusterName"] == ["A", "B", "C"]


def test_labels_preserve_ids_and_input_graph_and_load_context_once(context, monkeypatch):
    graph = two_communities()
    calls = []

    def load_context():
        calls.append(True)
        return context

    monkeypatch.setattr(model, "load_tokenizer_input", load_context)
    first = apply_bardosova(graph, use_major_component=False, num_trials=3)
    assert len(calls) == 1
    assert first.vs["id"] == graph.vs["id"]
    assert first.get_edgelist() == graph.get_edgelist()
    assert "ClusterIndex" not in graph.vs.attribute_names()
    assert first.vs["ClusterIndex"] == [0, 1, 0, 1, 0, 1]
    assert first.vs["ClusterName"][0].startswith("A - quantum particle")
    assert first.vs["ClusterName"][1].startswith("B - cancer protein")


def test_largest_component_and_name_length(context):
    graph = ig.Graph(n=4, edges=[(1, 2), (2, 3)])
    graph.vs["id"] = ["isolated", "a", "b", "c"]
    graph.vs["title"] = ["ignored", "long description about quantum particles"] * 2
    result = apply_bardosova(graph, tokenizer_input=context, num_trials=3, max_cluster_name_length=12)
    assert result.vs["id"] == ["a", "b", "c"]
    assert all(len(name) <= 12 for name in result.vs["ClusterName"])
    assert graph.vcount() == 4


def test_importance_keeps_the_original_relative_frequency_formula():
    scores = _token_importance(Counter({"quantum": 2, "shared": 1}), Counter({"quantum": 2, "shared": 3}), 2, 4)
    assert scores == {"quantum": 1.0, "shared": -0.5}
    assert _token_importance(Counter({"all": 2}), Counter({"all": 2}), 2, 2) == {"all": 1.0}


def test_keyword_redundancy_and_ties_are_deterministic():
    assert _select_keywords({"learning": 1, "machine": 1, "machine learning": 1, "other": 0.5}, 3) == ["machine learning", "other"]
    assert _select_keywords({"zebra": 1, "alpha": 1}, 1) == ["alpha"]


@pytest.mark.parametrize("options", [{"maximum_token_size": 0}, {"keywords_per_cluster": -1}, {"max_cluster_name_length": 0}, {"seed": 0}, {"num_trials": 0}])
def test_invalid_options_fail_clearly(context, options):
    with pytest.raises(ValueError):
        apply_bardosova(two_communities(), tokenizer_input=context, **options)


def test_legacy_class_entry_points_still_accept_positional_calls(context):
    assert WordLemmatizer.tokenizeString("network", 1, context) == [{"network"}]
    assert WordLemmatizer.tokenizeString(
        theString="network", maximumTokenSize=1, tokenizerInput=context,
        removeStopWords=True,
    ) == [{"network"}]
    assert ApplyBardosova.convert_membership_to_indices(["b", "a"]) == [1, 0]
    result = ApplyBardosova.apply_bardosova(two_communities(), tokenizer_input=context, num_trials=3)
    assert isinstance(result, ig.Graph)
    assert Treat.treat_abstract({"word": [0]}) == "word"


@pytest.mark.parametrize("abstract", [None, {}, [], {"word": [-1]}, {"word": [10**12]}, {"word": [True]}, {"word": [1]}, {"word": [0], "other": [0]}, {"word": "0"}])
def test_invalid_abstracts_return_empty_text_without_large_allocations(abstract):
    assert treat_abstract(abstract) == ""


def test_abstract_reconstruction_and_title_fallback():
    assert treat_abstract({"papers": [2], "Graph": [0], "of": [1, 3]}) == "Graph of papers of"
    assert treat_title(None) == "No title"
    assert treat_title("") == ""
    assert treat_title("Original title") == "Original title"


@pytest.mark.parametrize("value", [0, -1, 101, float("nan"), float("inf"), True])
def test_invalid_markov_time_is_rejected(value):
    with pytest.raises(ValueError, match="markov_time"):
        infomap_apply(two_communities(), markov_time=value)


def test_markov_time_is_passed_to_infomap(monkeypatch):
    import importlib
    module = importlib.import_module("app.ml.apply_bardosova")
    original = module.Options
    captured = {}
    def options(**kwargs):
        captured.update(kwargs)
        return original(**kwargs)
    monkeypatch.setattr(module, "Options", options)
    infomap_apply(two_communities(), num_trials=1, markov_time=2.5)
    assert captured["markov_time"] == 2.5
