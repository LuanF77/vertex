"""Reconstrução dos resumos fornecidos pelo OpenAlex."""

from html import unescape
import re


def abstract_text(index: dict[str, list[int]] | None) -> str:
    if not index:
        return ""
    words = sorted((position, word) for word, positions in index.items() for position in positions if position >= 0)
    text = unescape(re.sub(r"<[^>]*>", " ", " ".join(word for _, word in words)))
    if re.search(r"\b(?:no abstract available|abstract not available|an abstract is not available)\b", text, re.I):
        return ""
    return text.strip()
