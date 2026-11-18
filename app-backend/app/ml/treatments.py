"""Normalização dos campos de artigos recebidos do OpenAlex."""


def treat_abstract(abstract: dict[str, list[int]] | None) -> str:
    """Reconstrói o índice invertido; resumos ausentes ou inválidos retornam ''."""
    if not isinstance(abstract, dict) or not abstract:
        return ""

    words_by_position = {}
    for word, positions in abstract.items():
        if not isinstance(word, str) or not word or not isinstance(positions, list):
            return ""
        for position in positions:
            if isinstance(position, bool) or not isinstance(position, int) or position < 0:
                return ""
            if position in words_by_position:
                return ""
            words_by_position[position] = word

    # Validate continuity without allocating a list up to an untrusted position.
    if sorted(words_by_position) != list(range(len(words_by_position))):
        return ""
    return " ".join(words_by_position[index] for index in range(len(words_by_position)))


def treat_title(title: str | None) -> str:
    return "No title" if title is None else title


class Treat:
    """Nomes de entrada mantidos para compatibilidade com o código original."""

    treat_abstract = staticmethod(treat_abstract)
    treat_title = staticmethod(treat_title)
