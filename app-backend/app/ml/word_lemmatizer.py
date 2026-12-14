"""Tokenização e lematização em inglês para os rótulos das comunidades."""

from collections.abc import Callable
from pathlib import Path
import re
from typing import Protocol, TypedDict

import nltk
from nltk.corpus import stopwords
from nltk.stem import WordNetLemmatizer
from nltk.tokenize import sent_tokenize, word_tokenize

FILES_DIRECTORY = Path(__file__).resolve().parent / "files"
NLTK_DATA_DIRECTORY = Path(__file__).resolve().parents[2] / ".nltk_data"


class Lemmatizer(Protocol):
    def lemmatize(self, word: str, pos: str = "n") -> str: ...


class TokenizerContext(TypedDict):
    stopSet: set[str]
    lematizer: Lemmatizer
    punctuation: re.Pattern[str]
    sent_tokenize: Callable[[str], list[str]]
    replaceDictionary: dict[str, str]
    ignoreSet: set[str]


def get_wordnet_pos(treebank_tag: str) -> str:
    return {"J": "a", "V": "v", "N": "n", "R": "r"}.get(treebank_tag[:1], "")


def tokenizer_input(files_directory: str | Path = FILES_DIRECTORY) -> TokenizerContext:
    """Carrega os recursos uma vez por execução, sem baixar dados durante o processamento."""
    files_directory = Path(files_directory)
    replacements = {}
    dictionary_path = files_directory / "replaceDictionary.txt"
    dictionary_lines = dictionary_path.read_text(encoding="utf-8").splitlines()
    for line_number, line in enumerate(dictionary_lines, 1):
        if not line.strip():
            continue
        entry = line.split("\t")
        if len(entry) != 2 or not all(part.strip() for part in entry):
            raise ValueError(
                f"Entrada inválida em {dictionary_path.name}, linha {line_number}: "
                "use termo<TAB>substituição."
            )
        replacements[entry[0].strip().lower()] = entry[1].strip().lower()

    ignore_set = {
        line.strip().lower()
        for line in (files_directory / "ignoreSet.txt").read_text(encoding="utf-8").splitlines()
        if line.strip()
    }
    local_data = str(NLTK_DATA_DIRECTORY)
    if local_data not in nltk.data.path:
        nltk.data.path.insert(0, local_data)

    lemmatizer = WordNetLemmatizer()
    try:
        stop_set = set(stopwords.words("english"))
        # These calls validate and warm the NLTK resources before processing titles.
        sent_tokenize("Resource check.")
        nltk.pos_tag(["resource"])
        lemmatizer.lemmatize("papers")
    except LookupError as error:
        raise RuntimeError(
            "Recursos NLTK ausentes. Na raiz do projeto, execute: "
            "uv run --directory app-backend python -m nltk.downloader -d .nltk_data "
            "stopwords wordnet punkt_tab averaged_perceptron_tagger_eng"
        ) from error

    # Keep the original keys for callers that customize the tokenizer context.
    return {
        "stopSet": stop_set,
        "lematizer": lemmatizer,
        "punctuation": re.compile(r'[\[\]{}.!?,":;()|]'),
        "sent_tokenize": sent_tokenize,
        "replaceDictionary": replacements,
        "ignoreSet": ignore_set,
    }


def tokenize_string(
    text: str | None,
    maximum_token_size: int,
    tokenizer_input: TokenizerContext,
    remove_stop_words: bool = True, lemmatize: bool = True,
) -> list[set[str]]:
    """Retorna conjuntos de unigramas, bigramas etc., como no modelo original."""
    if (
        isinstance(maximum_token_size, bool)
        or not isinstance(maximum_token_size, int)
        or maximum_token_size < 1
    ):
        raise ValueError("maximum_token_size deve ser um inteiro positivo.")
    tokens: list[set[str]] = [set() for _ in range(maximum_token_size)]
    if text is None or text == "":
        return tokens
    if not isinstance(text, str):
        raise TypeError("O texto deve ser uma string ou None.")

    words = []
    normalized_text = ". ".join(text.split("::")).strip()
    for sentence in tokenizer_input["sent_tokenize"](normalized_text):
        for word, tag in nltk.pos_tag(word_tokenize(sentence)):
            if word.isdigit() or word[1:].isdigit():
                continue
            word = tokenizer_input["punctuation"].sub("", word).lower()
            if not word:
                continue
            pos = get_wordnet_pos(tag)
            lemmatizer = tokenizer_input["lematizer"]
            if lemmatize:
                word = lemmatizer.lemmatize(word, pos) if pos else lemmatizer.lemmatize(word)
            if not word or word in tokenizer_input["ignoreSet"]:
                continue
            if remove_stop_words and word in tokenizer_input["stopSet"]:
                continue
            words.append(tokenizer_input["replaceDictionary"].get(word, word))

    for word_index in range(len(words)):
        for token_size in range(min(word_index + 1, maximum_token_size)):
            tokens[token_size].add(
                " ".join(words[word_index - token_size:word_index + 1])
            )
    return tokens


class WordLemmatizer:
    """Nomes de entrada mantidos para compatibilidade com o código original."""

    get_wordnet_pos = staticmethod(get_wordnet_pos)
    tokenizerInput = staticmethod(tokenizer_input)

    @staticmethod
    def tokenizeString(
        theString: str | None,
        maximumTokenSize: int,
        tokenizerInput: TokenizerContext,
        removeStopWords: bool = True,
    ) -> list[set[str]]:
        return tokenize_string(
            theString, maximumTokenSize, tokenizerInput, removeStopWords
        )
