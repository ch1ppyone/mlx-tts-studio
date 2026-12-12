import fcntl
from pathlib import Path

import pytest

from engines import ENGINES, build_generate_kwargs
from extra_engines import EXTRA_ENGINES, MOSS_CODEC
from schemas import GenerationRequest


def test_disconnected_volume_never_falls_back_to_internal(api, monkeypatch, tmp_path):
    client, module = api
    disk = tmp_path / "KINGSTON"
    disk.mkdir()
    internal = tmp_path / "internal"
    monkeypatch.setattr(module, "MODEL_VOLUME", disk)
    monkeypatch.setattr(module, "HF_CACHE_DIR", internal)
    monkeypatch.setattr(
        module.model_manager, "install", lambda *a: pytest.fail("download")
    )
    response = client.get("/api/models").json()
    assert response["volumes"]["KINGSTON"] is None
    assert sum(i["offline"] for i in response["items"]) == 5
    for name, cfg in EXTRA_ENGINES.items():
        repo = cfg["default_model"]
        assert module._cache_for(repo) is None
        assert (
            client.post(
                "/api/generate", json={"engine": name, "text": "Test"}
            ).status_code
            == 409
        )
        for action in ["download", "update", "remove"]:
            assert (
                client.post(
                    "/api/models",
                    json={"model": repo, "action": action},
                    headers={"X-Studio-Action": "models"},
                ).status_code
                == 409
            )
    assert not internal.exists() and not list(disk.iterdir())
    assert module._cache_for(ENGINES["kokoro"]["default_model"]) == internal


def test_partial_and_complete_snapshots_on_second_volume(api, tmp_path, monkeypatch):
    client, module = api
    disk = tmp_path / "KINGSTON"
    disk.mkdir()
    monkeypatch.setattr(module, "MODEL_VOLUME", disk)
    monkeypatch.setattr(module, "HF_CACHE_DIR", tmp_path / "internal")
    monkeypatch.setattr(Path, "is_mount", lambda path: path == disk)
    cache = disk / "MLX Studio/huggingface/hub"

    def prepare(repo):
        assert module._cache_for(repo) == cache
        root = module.model_manager.folder(cache, repo)
        path = root / "snapshots" / ("b" * 40)
        path.mkdir(parents=True)
        for name in module.REQUIRED[repo]:
            target = path / name
            target.parent.mkdir(exist_ok=True)
            target.write_bytes(
                b'{"weight_map":{"a":"model.safetensors"}}'
                if name.endswith("index.json")
                else b"{}"
            )
        (path / "model.safetensors").write_bytes(b"test")
        return path

    repo = ENGINES["moss"]["default_model"]
    monkeypatch.setitem(module.model_manager._revision_sizes, "b" * 40, 1000)
    path = prepare(repo)
    assert module._model_cache_snapshot_dir(repo) is None
    prepare(MOSS_CODEC)
    assert module._model_cache_snapshot_dir(repo) == path
    vox = ENGINES["voxtral"]["default_model"]
    v = prepare(vox)
    (v / "model-00002-of-00002.safetensors").unlink()
    assert module._model_cache_snapshot_dir(vox) is None
    folder = v.parent.parent / "blobs"
    folder.mkdir()
    (folder / "weights.1234.incomplete").write_bytes(b"1234")
    lock = cache / ".locks" / folder.parent.name / "weights.lock"
    lock.parent.mkdir(parents=True)
    with lock.open("w") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        items = client.get("/api/models").json()["items"]
        assert next(i for i in items if i["model"] == vox)["downloading"]
    items = client.get("/api/models").json()["items"]
    assert next(i for i in items if i["model"] == repo)["total_bytes"] == 2000
    item = next(i for i in items if i["model"] == vox)
    assert item["partial_bytes"] == 4 and not item["downloading"]


def test_new_adapter_settings_and_validation(api):
    client, _ = api
    for name, cfg in EXTRA_ENGINES.items():
        req = GenerationRequest(engine=name, text="hello", stream=True)
        options = build_generate_kwargs(name, None, req.model_dump(exclude_none=True))
        assert options.get("stream", False) == cfg["capabilities"]["streaming"]
        if cfg["voices"]:
            assert options["voice"] == cfg["default_voice"]
        if name == "omnivoice":
            assert options["language"] == "ru"
        assert (
            client.post(
                "/api/generate",
                json={"engine": name, "text": "hi", "voice": "bad/voice"},
            ).status_code
            == 422
        )
    ref = "a" * 32 + ".wav"
    assert (
        client.post(
            "/api/generate", json={"engine": "moss", "text": "[S1] Hi", "ref_id_2": ref}
        ).status_code
        == 422
    )
    assert (
        GenerationRequest(engine="moss", text="Hi", ref_id=ref, ref_id_2=ref).ref_id_2
        == ref
    )
