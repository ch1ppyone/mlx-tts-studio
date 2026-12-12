import importlib
import sys

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("MLX_TTS_AUDIO_DIR", str(tmp_path / "audio"))
    monkeypatch.setenv("MLX_TTS_REF_DIR", str(tmp_path / "refs"))
    sys.modules.pop("config", None)
    sys.modules.pop("app", None)
    module = importlib.import_module("app")
    with TestClient(module.app) as client:
        yield client, module
