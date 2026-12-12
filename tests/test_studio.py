import io
import wave

import model_manager


def test_voxtral_tokenizer_accepts_voice_metadata():
    from mistral_common.tokens.tokenizers.audio import AudioConfig, AudioSpectrogramConfig
    from extra_engines import EXTRA_ENGINES

    # Minimal audio metadata from the Voxtral 2603 Tekken tokenizer.
    config = AudioConfig(
        sampling_rate=24000,
        frame_rate=12.5,
        encoding_config=AudioSpectrogramConfig(
            num_mel_bins=128, hop_length=160, window_size=400
        ),
        voice_num_audio_tokens={"casual_male": 147, "casual_female": 214},
    )
    assert EXTRA_ENGINES["voxtral"]["default_voice"] in config.voice_num_audio_tokens


def test_merge_keeps_order_and_inserts_only_one_pause(api):
    client, module = api

    def save(text, value):
        data = io.BytesIO()
        with wave.open(data, "wb") as track:
            track.setparams((1, 2, 24000, 0, "NONE", ""))
            track.writeframes(value * 2400)
        return module._library.save(
            data.getvalue(), {"engine": "kokoro", "model": "demo", "text": text}, {}
        )

    a = save("a", b"\x01\x00")
    b = save("b", b"\x02\x00")
    result = client.post("/api/merge", json={"ids": [b, a], "pause_ms": 250}).json()
    assert result["settings"]["text"] == "b\na"
    assert result["stats"]["duration"] == "0.45"
    module._library.delete(a)
    with wave.open(str(module._library.path(result["id"]))) as output:
        assert output.readframes(10800) == (
            b"\x02\x00" * 2400 + bytes(12000) + b"\x01\x00" * 2400
        )
    assert client.post("/api/merge", json={"ids": [a]}).status_code == 404
    assert client.post("/api/merge", json={"ids": ["../x"]}).status_code == 422


def test_cache_actions_are_scoped_to_one_repository(api, tmp_path, monkeypatch):
    client, module = api
    cache = tmp_path / "hub"
    monkeypatch.setattr(module, "HF_CACHE_DIR", cache)
    repo = "mlx-community/Kokoro-82M-bf16"
    revision = "a" * 40

    def download(name, *, revision, cache_dir, max_workers, **kwargs):
        assert cache_dir == cache
        snapshot = model_manager.folder(cache, name) / "snapshots" / revision
        snapshot.mkdir(parents=True)
        (snapshot / "config.json").write_text("{}")
        (snapshot / "model.safetensors").write_bytes(b"weights")
        return snapshot

    other = download("other/repo", revision=revision, cache_dir=cache, max_workers=1)
    monkeypatch.setattr(model_manager, "snapshot_download", download)
    monkeypatch.setattr(model_manager, "latest", lambda _: {"revision": revision})
    headers = {"X-Studio-Action": "models"}
    action = {"model": repo, "action": "download"}
    assert client.post("/api/models", json=action).status_code == 403
    assert client.post("/api/models", json=action, headers=headers).status_code == 200
    items = client.get("/api/models").json()["items"]
    item = next(i for i in items if i["model"] == repo)
    assert item["revision"] == revision and item["disk_bytes"] >= 7
    action["action"] = "remove"
    assert client.post("/api/models", json=action, headers=headers).status_code == 200
    assert not model_manager.folder(cache, repo).exists()
    assert (other / "model.safetensors").read_bytes() == b"weights"
