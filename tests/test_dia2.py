import sys
import threading
from pathlib import Path
import pytest
import dia2_runtime


def make_runtime(tmp_path, monkeypatch, script):
    binary = tmp_path / "fake-dia2"
    binary.write_text(f"#!{sys.executable}\n" + script)
    binary.chmod(0o755)
    monkeypatch.setattr(dia2_runtime, "runtime_binary", lambda: binary)
    for name in ("model.safetensors", "mimi.safetensors", "config.json"):
        (tmp_path / name).write_text("")
    return dia2_runtime.Dia2Runtime(tmp_path)


def test_native_bridge_reads_wav_and_statistics(tmp_path, monkeypatch):
    runtime = make_runtime(
        tmp_path,
        monkeypatch,
        """import json, sys, wave
request = json.load(sys.stdin)
with wave.open(request['output'], 'wb') as audio:
    audio.setnchannels(1); audio.setsampwidth(2); audio.setframerate(24000); audio.writeframes(b'\\x01\\x00' * 24000)
print('TTS_STUDIO_RESULT ' + json.dumps({'duration': 1, 'seconds': 2, 'memoryGB': .5}))
""",
    )
    wav, stats = runtime.generate_wav({"text": "[S1] Hello"}, None, None)
    assert wav[:4] == b"RIFF"
    assert stats["duration"] == "1.00"
    assert stats["rtf"] == "0.50x"


def test_native_bridge_terminates_cancelled_process(tmp_path, monkeypatch):
    runtime = make_runtime(tmp_path, monkeypatch, "import time\ntime.sleep(30)\n")
    cancel = threading.Event()
    cancel.set()
    with pytest.raises(InterruptedError):
        runtime.generate_wav({"text": "Hello"}, None, None, cancel)


def test_dia2_rejects_unsupported_speakers_and_missing_transcript(monkeypatch):
    from pydantic import ValidationError
    from schemas import ENGINES, GenerationRequest

    repo = "mlx-community/Dia2-2B-bf16"
    monkeypatch.setitem(ENGINES, "dia2", {
        "default_model": repo, "models": [{"id": repo}],
        "languages": [{"id": "en"}], "capabilities": {"streaming": False},
    })
    for options in (
        {"text": "[S3] Hello"},
        {"text": "[S1] Hello", "ref_id": "a" * 32 + ".wav"},
        {"text": "[S1] Hello", "max_duration": 121},
    ):
        with pytest.raises(ValidationError):
            GenerationRequest(engine="dia2", **options)
    valid = GenerationRequest(engine="dia2", text="[S1] Hello [S2] Hi", stream=True)
    assert valid.stream is False
