from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from app import config, main


def test_environment_paths_do_not_depend_on_working_directory(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    calls: list[tuple[Path, bool]] = []

    def record_load(path: Path, *, override: bool) -> bool:
        calls.append((path, override))
        return False

    # Do not open any real .env during tests.
    monkeypatch.setattr(config, "load_dotenv", record_load)
    monkeypatch.chdir(tmp_path)
    config.load_environment()
    assert calls == [
        (config.BACKEND_DIRECTORY / ".env", False),
        (config.BACKEND_DIRECTORY.parent / ".env", False),
    ]
    assert all(path.is_absolute() for path, _ in calls)


def test_backend_startup_loads_environment_once(monkeypatch: pytest.MonkeyPatch):
    calls: list[bool] = []
    monkeypatch.setattr(main, "load_environment", lambda: calls.append(True))
    with TestClient(main.app) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/health").status_code == 200
    assert calls == [True]
