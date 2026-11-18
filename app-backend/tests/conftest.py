import importlib
import re

import pytest

from app.ml.word_lemmatizer import TokenizerContext


class FakeLemmatizer:
    def lemmatize(self, word: str, pos: str = "n") -> str:
        return {"networks": "network", "mice": "mouse"}.get(word, word)


@pytest.fixture
def context(monkeypatch: pytest.MonkeyPatch) -> TokenizerContext:
    """Tokenização controlada, sem downloads de corpora nos testes."""
    module = importlib.import_module("app.ml.word_lemmatizer")
    monkeypatch.setattr(module, "word_tokenize", str.split)
    monkeypatch.setattr(module.nltk, "pos_tag", lambda words: [(word, "NN") for word in words])
    return {
        "stopSet": {"the", "and", "with"},
        "ignoreSet": {"study"},
        "replaceDictionary": {"ai": "artificial intelligence"},
        "punctuation": re.compile(r'[\[\]{}.!?,":;()|]'),
        "sent_tokenize": lambda text: text.split(". "),
        "lematizer": FakeLemmatizer(),
    }
