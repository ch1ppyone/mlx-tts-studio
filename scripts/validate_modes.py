"""Validate selected engines and main modes on Metal; use only synthetic references."""

import asyncio
import argparse
import io
import json
import os
from pathlib import Path
import sys
import threading
import time
import traceback
import wave

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / ".cache/model-validation/modes"
OUTPUT.mkdir(parents=True, exist_ok=True)
os.environ["MLX_TTS_REF_DIR"] = str(OUTPUT / "refs")
os.environ["MLX_TTS_AUDIO_DIR"] = str(OUTPUT / "library")
os.environ["HF_HUB_OFFLINE"] = "1"
sys.path.insert(0, str(ROOT / "app"))
import app
from schemas import GenerationRequest
import numpy as np

REFERENCE = ROOT / ".cache/model-validation/reference.wav"
REFERENCE_TEXT = "Hello. This is a reference voice."
CASE_TEXT = "Hello. This is a short voice test."
DIALOGUE = "[S1] Hello! How are you? [S2] I am fine, thank you."
CASES = [
    (
        "qwen-preset-en",
        "qwen3",
        None,
        {"text": CASE_TEXT, "voice": "Ryan", "lang_code": "en", "stream": True},
    ),
    (
        "qwen-preset-ru",
        "qwen3",
        None,
        {
            "text": "Привет! Сегодня мы проверяем новый голос.",
            "voice": "Ryan",
            "lang_code": "ru",
            "stream": True,
        },
    ),
    (
        "qwen-clone",
        "qwen3",
        "mlx-community/Qwen3-TTS-12Hz-1.7B-Base-bf16",
        {"text": CASE_TEXT, "lang_code": "en", "ref": True, "stream": True},
    ),
    (
        "kokoro-en",
        "kokoro",
        None,
        {"text": CASE_TEXT, "voice": "af_heart", "lang_code": "en"},
    ),
    (
        "kokoro-es",
        "kokoro",
        None,
        {
            "text": "Hola. Esta es una prueba de voz.",
            "voice": "ef_dora",
            "lang_code": "es",
        },
    ),
    (
        "chatterbox-en",
        "chatterbox",
        None,
        {"text": CASE_TEXT, "lang_code": "en", "ref": True},
    ),
    (
        "chatterbox-ru",
        "chatterbox",
        None,
        {
            "text": "Привет! Сегодня мы проверяем новый голос.",
            "lang_code": "ru",
            "ref": True,
        },
    ),
    (
        "chatterbox-expressive",
        "chatterbox",
        None,
        {"text": CASE_TEXT, "lang_code": "en", "ref": True, "exaggeration": 0.7},
    ),
    (
        "chatterbox-ru-reference",
        "chatterbox",
        None,
        {
            "text": "Доброе утро! Это проверка русского голоса.",
            "lang_code": "ru",
            "ref": True,
            "reference_file": "qwen-preset-ru.wav",
            "reference_text": "Привет! Сегодня мы проверяем новый голос.",
        },
    ),
    ("voxcpm2-en", "voxcpm2", None, {"text": CASE_TEXT}),
    (
        "voxcpm2-ru",
        "voxcpm2",
        None,
        {"text": "Привет! Сегодня мы проверяем новый голос.", "language": "ru"},
    ),
    (
        "voxcpm2-design",
        "voxcpm2",
        None,
        {
            "text": CASE_TEXT,
            "instruct": "A calm adult male narrator with a warm, clear voice.",
        },
    ),
    ("voxcpm2-clone", "voxcpm2", None, {"text": CASE_TEXT, "ref": True}),
    (
        "qwen-design",
        "qwen3",
        "mlx-community/Qwen3-TTS-12Hz-1.7B-VoiceDesign-8bit",
        {
            "text": CASE_TEXT,
            "lang_code": "en",
            "instruct": "A calm adult man speaking clearly at a natural pace.",
            "stream": True,
        },
    ),
    ("dia2-dialogue", "dia2", None, {"text": DIALOGUE, "max_duration": 20, "seed": 7}),
    (
        "dia2-reference",
        "dia2",
        None,
        {"text": DIALOGUE, "max_duration": 20, "seed": 7, "ref": True},
    ),
]


def weights_ready(engine, repo):
    path = app._model_cache_snapshot_dir(repo)
    if not path:
        return False
    if engine == "dia2":
        return (path / "mimi.safetensors").exists()
    if engine == "qwen3":
        return (path / "speech_tokenizer/model.safetensors").exists()
    return True


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", help="Run one named case and retain other report results")
    args = parser.parse_args()
    if args.only and args.only not in {case[0] for case in CASES} | {"dia2-cancel"}:
        parser.error("Unknown case: " + args.only)
    report_path = ROOT / "reports/mode-validation-2026-11-03.json"
    results = (
        [item for item in json.loads(report_path.read_text())["results"] if item["case"] != args.only]
        if args.only and report_path.exists() else []
    )
    for name, engine, repo, options in CASES:
        if args.only and name != args.only:
            continue
        repo = repo or app.ENGINES[engine]["default_model"]
        body = dict(options)
        reference = bool(body.pop("ref", False))
        reference_path = OUTPUT / body.pop("reference_file") if "reference_file" in body else REFERENCE
        reference_text = body.pop("reference_text", REFERENCE_TEXT)
        language = body.pop("language", body.get("lang_code", "en"))
        body.update(engine=engine, model=repo)
        body.setdefault("max_tokens", 512)
        if reference:
            body.update(ref_id="a" * 32 + ".wav", ref_text=reference_text)
        print("MODE", name, repo, flush=True)
        deadline = time.monotonic() + 1800
        while not weights_ready(engine, repo):
            if time.monotonic() > deadline:
                raise RuntimeError("Timed out waiting for checkpoint: " + repo)
            await asyncio.sleep(2)
        try:
            import mlx.core as mx

            mx.random.seed(7)
            request = GenerationRequest(**body)
            model = await app._inference(app._load_model_sync, engine, repo)
            chunks = []
            wav, stats = await app._inference(
                app._generate_sync,
                engine,
                model,
                request.model_dump(exclude_none=True),
                str(reference_path) if reference else None,
                reference_text if reference else None,
                None,
                lambda ev: chunks.append(ev),
            )
            path = OUTPUT / (name + ".wav")
            path.write_bytes(wav)
            with wave.open(io.BytesIO(wav)) as audio:
                rate = audio.getframerate()
                channels = audio.getnchannels()
                n = audio.getnframes()
                samples = (
                    np.frombuffer(audio.readframes(n), dtype="<i2").astype(float)
                    / 32768
                )
            rms = float(np.sqrt(np.mean(samples**2)))
            assert n / rate >= 0.2 and rms > 0.0001 and channels == 1, (
                "Empty/silent audio"
            )
            result = {
                "case": name,
                "engine": engine,
                "repo": repo,
                "status": "pass",
                "text": body["text"],
                "language": language,
                "sample_rate": rate,
                "duration_seconds": round(n / rate, 3),
                "rms": round(rms, 6),
                "stream_chunks": len(chunks),
                "audio_file": str(path.relative_to(ROOT)),
                "stats": stats,
                "reference_file": str(reference_path.relative_to(ROOT)) if reference else None,
            }
        except Exception:
            result = {
                "case": name,
                "engine": engine,
                "repo": repo,
                "status": "fail",
                "error": traceback.format_exc(),
            }
        results.append(result)
        report_path.write_text(
            json.dumps(
                {
                    "scope": "All engines and main modes, using synthetic references. No perceptual or speaker-similarity scores.",
                    "results": results,
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        print(
            result["status"].upper(),
            name,
            result.get("duration_seconds"),
            result.get("error", "").splitlines()[-1:] or "",
            flush=True,
        )
    # Real native cancellation: interrupt a longer Dia2 render, then verify it exits.
    if "dia2" in app.ENGINES and (not args.only or args.only == "dia2-cancel"):
        cancel = threading.Event()
        loop = asyncio.get_running_loop()
        loop.call_later(1, cancel.set)
        model = await app._inference(
            app._load_model_sync, "dia2", app.ENGINES["dia2"]["default_model"]
        )
        started = time.monotonic()
        try:
            await app._inference(
                app._generate_sync,
                "dia2",
                model,
                {"text": DIALOGUE * 20, "max_duration": 120},
                None,
                None,
                cancel,
            )
            result = {
                "case": "dia2-cancel",
                "status": "fail",
                "error": "Cancellation was not raised",
            }
        except InterruptedError:
            result = {
                "case": "dia2-cancel",
                "engine": "dia2",
                "status": "pass",
                "seconds": round(time.monotonic() - started, 2),
            }
        results.append(result)
        report_path.write_text(
            json.dumps(
                {
                    "scope": "All engines and main modes, using synthetic references. No perceptual or speaker-similarity scores.",
                    "results": results,
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        print("CANCEL", result, flush=True)
    app._executor.shutdown()


asyncio.run(main())
