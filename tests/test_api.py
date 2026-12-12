import asyncio
import json
import threading
import time

from engines import ENGINES, build_generate_kwargs


def events(response):
    return [
        json.loads(line[6:])
        for line in response.text.splitlines()
        if line.startswith("data: ")
    ]


def test_generation_stream_is_persisted_and_downloadable(api, monkeypatch):
    client, module = api
    monkeypatch.setattr(module, "_load_model_sync", lambda *args: object())

    def synth(
        engine, model, body, ref_path=None, ref_text=None, cancel_event=None, emit=None
    ):
        assert body["text"] == "Hello"
        emit({"s": "audio_chunk", "pcm": "AAA=", "sample_rate": 24000})
        return b"RIFFtest", {"duration": "1.0"}

    monkeypatch.setattr(module, "_generate_sync", synth)
    response = client.post(
        "/api/generate", json={"engine": "kokoro", "text": "Hello", "stream": True}
    )
    stream = events(response)
    assert [event["s"] for event in stream] == [
        "queued",
        "downloading",
        "generating",
        "audio_chunk",
        "done",
    ]
    audio_id = stream[-1]["id"]
    assert client.head(f"/api/audio/{audio_id}").headers["content-length"] == "8"
    assert client.get(f"/api/audio/{audio_id}").content == b"RIFFtest"
    history = client.get("/api/history").json()["items"]
    assert history[0]["settings"]["model"] == ENGINES["kokoro"]["default_model"]
    assert client.get("/api/history", params={"engine": "qwen3"}).json()["items"] == []
    assert client.delete(f"/api/audio/{audio_id}").status_code == 200
    assert client.get(f"/api/audio/{audio_id}").status_code == 404
    assert module._jobs == {}


def test_invalid_inputs_do_not_load_model(api, monkeypatch):
    client, module = api

    def should_not_load(*args):
        raise AssertionError("Validation must happen before model loading")

    monkeypatch.setattr(module, "_load_model_sync", should_not_load)
    for body in [
        {"text": "  "},
        {"text": "a" * 20001},
        {"text": "x", "temperature": -1},
        {"text": "x", "model": "arbitrary/repository"},
        {"text": "x", "ref_id": "../secret"},
        {"text": "x", "model": "mlx-community/Qwen3-TTS-12Hz-1.7B-Base-bf16"},
        {"text": "x", "model": "mlx-community/Qwen3-TTS-12Hz-1.7B-VoiceDesign-bf16"},
        {"text": "x", "engine": "kokoro", "voice": "unknown"},
        {"text": "x", "lang_code": "unsupported"},
    ]:
        assert client.post("/api/generate", json=body).status_code == 422
    assert client.post("/api/cancel").status_code == 422
    assert client.post("/api/preview", json={"model": "other/model"}).status_code == 422


def test_upload_rejects_oversize_empty_and_unknown_format(api, monkeypatch):
    client, module = api
    monkeypatch.setattr(module, "MAX_UPLOAD_BYTES", 4)
    assert (
        client.post("/api/upload-ref", files={"file": ("a.wav", b"12345")}).status_code
        == 413
    )
    assert (
        client.post("/api/upload-ref", files={"file": ("a.wav", b"")}).status_code
        == 400
    )
    assert (
        client.post("/api/upload-ref", files={"file": ("a.exe", b"123")}).status_code
        == 415
    )
    assert list(module.REF_DIR.iterdir()) == []


def test_engine_arguments_use_runtime_language_codes():
    assert (
        build_generate_kwargs("qwen3", None, {"lang_code": "ru"})["lang_code"]
        == "russian"
    )
    assert (
        build_generate_kwargs("kokoro", None, {"lang_code": "en-gb"})["lang_code"]
        == "b"
    )
    assert build_generate_kwargs("qwen3", None, {"stream": True})["stream"] is True


def test_cancel_targets_one_job_and_retains_model_lock(api, monkeypatch):
    client, module = api
    started = threading.Event()
    finish = threading.Event()
    loads = []
    monkeypatch.setattr(
        module, "_load_model_sync", lambda *args: loads.append(args) or object()
    )

    def synth(*args):
        started.set()
        assert finish.wait(5)
        return b"RIFFtest", {}

    monkeypatch.setattr(module, "_generate_sync", synth)
    results = {}

    def request(job_id):
        results[job_id] = events(
            client.post(
                "/api/generate",
                json={"engine": "kokoro", "text": "Hello", "job_id": job_id},
            )
        )

    first, second = "first-job-12345678", "second-job-12345678"
    thread_one = threading.Thread(target=request, args=(first,))
    thread_two = threading.Thread(target=request, args=(second,))
    thread_one.start()
    assert started.wait(5)
    thread_two.start()
    deadline = time.monotonic() + 5
    while second not in module._jobs and time.monotonic() < deadline:
        time.sleep(0.01)
    assert second in module._jobs
    assert client.post("/api/cancel", json={"job_id": second}).status_code == 200
    thread_two.join(timeout=5)
    assert results[second][-1]["s"] == "cancelled"
    assert len(loads) == 1
    assert not module._jobs[first]["cancel"].is_set()
    assert client.post("/api/preview", json={"engine": "kokoro"}).status_code == 409
    finish.set()
    thread_one.join(timeout=5)
    assert results[first][-1]["s"] == "done"
    assert module._jobs == {}


def test_timeout_keeps_lock_until_native_work_exits(api, monkeypatch):
    client, module = api
    started = threading.Event()
    finish = threading.Event()
    monkeypatch.setattr(module, "GENERATION_TIMEOUT", 0.8)
    monkeypatch.setattr(module, "_load_model_sync", lambda *args: object())

    def synth(*args):
        started.set()
        finish.wait(5)
        return b"RIFFtest", {}

    monkeypatch.setattr(module, "_generate_sync", synth)
    result = {}
    worker = threading.Thread(
        target=lambda: result.update(
            response=client.post(
                "/api/generate", json={"engine": "kokoro", "text": "Hello"}
            )
        )
    )
    worker.start()
    assert started.wait(5)
    worker.join(timeout=2)
    try:
        assert events(result["response"])[-1]["m"] == "Generation timed out"
        assert module._gen_lock.locked()
        assert module._jobs
    finally:
        finish.set()
    deadline = time.monotonic() + 5
    while module._jobs and time.monotonic() < deadline:
        time.sleep(0.01)
    assert module._jobs == {}
    assert not module._gen_lock.locked()


def test_metadata_only_and_incomplete_shards_are_not_cached(api, tmp_path, monkeypatch):
    _, module = api
    monkeypatch.setattr(module, "HF_CACHE_DIR", tmp_path)
    snapshot = tmp_path / "models--example--model" / "snapshots" / "revision"
    snapshot.mkdir(parents=True)
    (snapshot / "config.json").write_text("{}")
    assert module._model_cache_state("example/model") == "not_cached"
    (snapshot / "model.safetensors.index.json").write_text(
        json.dumps({"weight_map": {"a": "one.safetensors", "b": "two.safetensors"}})
    )
    (snapshot / "one.safetensors").write_bytes(b"weights")
    assert module._model_cache_state("example/model") == "not_cached"
    (snapshot / "two.safetensors").write_bytes(b"weights")
    assert module._model_cache_state("example/model") == "cached"


def test_dia2_codec_alone_does_not_mark_checkpoint_complete(api, tmp_path, monkeypatch):
    _, module = api
    monkeypatch.setattr(module, "HF_CACHE_DIR", tmp_path)
    snapshot = tmp_path / "models--mlx-community--Dia2-2B-bf16" / "snapshots" / "revision"
    snapshot.mkdir(parents=True)
    (snapshot / "mimi.safetensors").write_bytes(b"codec")
    assert module._model_cache_state("mlx-community/Dia2-2B-bf16") == "not_cached"
    (snapshot / "model.safetensors").write_bytes(b"decoder")
    assert module._model_cache_state("mlx-community/Dia2-2B-bf16") == "cached"


def test_disconnect_cancels_own_job_without_releasing_busy_model(api, monkeypatch):
    client, module = api
    started = threading.Event()
    finish = threading.Event()
    monkeypatch.setattr(module, "_load_model_sync", lambda *args: object())

    def synth(*args):
        started.set()
        finish.wait(5)
        return b"RIFFtest", {}

    monkeypatch.setattr(module, "_generate_sync", synth)

    async def disconnect():
        from schemas import GenerationRequest

        response = await module.generate(
            GenerationRequest(
                engine="kokoro", text="Hello", job_id="disconnect-12345678"
            )
        )
        iterator = response.body_iterator
        assert "queued" in await anext(iterator)
        assert "downloading" in await anext(iterator)
        assert "generating" in await anext(iterator)
        assert await asyncio.to_thread(started.wait, 5)
        await iterator.aclose()
        try:
            assert module._jobs["disconnect-12345678"]["cancel"].is_set()
            assert module._gen_lock.locked()
        finally:
            finish.set()
        while module._jobs:
            await asyncio.sleep(0.01)
        assert not module._gen_lock.locked()
        assert module._library.history() == []

    client.portal.call(disconnect)


def test_new_model_capabilities_and_parameter_contracts(api):
    client, _ = api
    catalog = client.get("/api/config").json()["engines"]
    assert catalog["chatterbox"]["default_model"].endswith("chatterbox-multilingual-v3")
    assert len(catalog["chatterbox"]["languages"]) == 23
    assert len(catalog["voxcpm2"]["languages"]) == 30
    assert catalog["voxcpm2"]["capabilities"]["language_select"] is False
    assert (
        client.post(
            "/api/generate", json={"engine": "chatterbox", "text": "Привет"}
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/generate",
            json={"engine": "voxcpm2", "text": "Привет", "cfg_value": 1.9},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/generate",
            json={"engine": "voxcpm2", "text": "Привет", "inference_timesteps": 31},
        ).status_code
        == 422
    )
    from schemas import GenerationRequest

    chatter = GenerationRequest(
        engine="chatterbox", text="Привет", ref_id="a" * 32 + ".wav", stream=True
    )
    assert chatter.lang_code == "ru"
    assert chatter.stream is False
    kwargs = build_generate_kwargs(
        "chatterbox", None, chatter.model_dump(exclude_none=True)
    )
    assert kwargs["lang_code"] == "ru"
    assert kwargs["max_new_tokens"] == 1024
    assert "voice" not in kwargs
    vox = GenerationRequest(
        engine="voxcpm2", text="Привет", instruct="A calm voice", stream=True
    )
    assert vox.stream is False
    kwargs = build_generate_kwargs("voxcpm2", None, vox.model_dump(exclude_none=True))
    assert kwargs["instruct"] == "A calm voice"
    assert kwargs["inference_timesteps"] == 10
    assert kwargs["cfg_value"] == 2
    assert "lang_code" not in kwargs


def test_cached_model_loading_uses_local_weights(api, tmp_path, monkeypatch):
    import sys
    import types

    _, module = api
    captured = {}

    def load(source, **kwargs):
        captured.update(source=source, **kwargs)
        return object()

    fake_tts = types.ModuleType("mlx_audio.tts")
    fake_tts.load = load
    monkeypatch.setitem(sys.modules, "mlx_audio.tts", fake_tts)
    monkeypatch.setattr(module, "_model_cache_snapshot_dir", lambda repo: tmp_path)
    module._load_model_sync("voxcpm2", "mlx-community/VoxCPM2-4bit")
    assert captured["source"] == tmp_path
    assert captured["model_type"] == "voxcpm2"
