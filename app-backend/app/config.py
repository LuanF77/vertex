"""Configuração local carregada somente na inicialização do backend."""

from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIRECTORY = Path(__file__).resolve().parents[1]


def load_environment() -> None:
    # Variáveis do processo prevalecem; o .env do backend precede o da raiz.
    for directory in (BACKEND_DIRECTORY, BACKEND_DIRECTORY.parent):
        load_dotenv(directory / ".env", override=False)
