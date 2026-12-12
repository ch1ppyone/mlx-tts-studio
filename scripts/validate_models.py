"""Run real inference for every catalog checkpoint, in isolated GPU processes.

Run after scripts/audit_models.py and downloading the audited revisions.
Results are structural audio checks, not a human listening-quality benchmark.
"""

from __future__ import annotations

import argparse
import asyncio
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import traceback
import wave

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
from engines import ENGINES

REFERENCE_TEXT = "Hello. This is a reference voice."


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", nargs=2, metavar=("ENGINE", "MODEL"))
    parser.add_argument("--output", type=Path, default=ROOT / ".cache/model-validation")
    parser.add_argument(
        "--audit", type=Path, default=ROOT / "reports/model-revisions-2026-11-03.json"
    )
    parser.add_argument(
        "--report", type=Path, default=ROOT / "reports/model-validation-2026-11-03.json"
    )
    parser.add_argument("--only", default="")
    parser.add_argument("--wait-seconds", type=int, default=3600)
    return parser.parse_args()


def name_for(repo):
    return repo.replace("/", "--")


def run_worker(engine, repo, output):
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["MLX_TTS_REF_DIR"] = str(output / "refs")
    os.environ["MLX_TTS_AUDIO_DIR"] = str(output / "library")
    import app
    import mlx.core as mx
    import numpy as np

    async def render():
        mx.random.seed(7)
        reference = output / "reference.wav"
        body = {
            "engine": engine,
            "model": repo,
            "text": "Hello. This is a short voice test.",
            "max_tokens": 512,
        }
        ref_path = ref_text = None
        if engine == "qwen3":
            body.update(voice="Ryan", lang_code="en", stream=True)
            if "Base" in repo:
                ref_path, ref_text = str(reference), REFERENCE_TEXT
                body["ref_id"] = "a" * 32 + ".wav"
            elif "VoiceDesign" in repo:
                body["voice"] = ""
                body["instruct"] = (
                    "A calm adult man speaking clearly at a natural pace."
                )
        elif engine == "kokoro":
            body.update(voice="af_heart", lang_code="en", stream=True)
            if repo == ENGINES["kokoro"]["default_model"]:
                body["text"] = REFERENCE_TEXT
        elif engine == "moss":
            body["text"] = "[S1] Привет! Как дела? [S2] Отлично, спасибо."
        elif engine == "omnivoice":
            body.update(lang_code="ru", text="Привет! Как твои дела?")
        elif engine == "dia2":
            body.update(
                text="[S1] Hello! How are you? [S2] I am fine, thank you.",
                lang_code="en",
                max_duration=20,
                seed=7,
            )
        elif engine == "chatterbox":
            body.update(lang_code="en", ref_id="a" * 32 + ".wav")
            ref_path = str(reference)
        elif engine == "voxcpm2":
            body["inference_timesteps"] = 10
        from schemas import GenerationRequest

        validated = GenerationRequest(**body).model_dump(exclude_none=True)
        started = time.monotonic()
        model = await app._inference(app._load_model_sync, engine, repo)
        load_seconds = time.monotonic() - started
        chunks = []
        wav, stats = await app._inference(
            app._generate_sync,
            engine,
            model,
            validated,
            ref_path,
            ref_text,
            None,
            lambda item: chunks.append(item),
        )
        path = output / (name_for(repo) + ".wav")
        path.write_bytes(wav)
        if engine == "kokoro" and repo == ENGINES["kokoro"]["default_model"]:
            reference.write_bytes(wav)
        with wave.open(io.BytesIO(wav)) as audio:
            rate, channels, frames = (
                audio.getframerate(),
                audio.getnchannels(),
                audio.getnframes(),
            )
            assert audio.getsampwidth() == 2, "Expected PCM16"
            samples = (
                np.frombuffer(audio.readframes(frames), dtype="<i2").astype(float)
                / 32768
            )
        duration = frames / rate
        rms = float(np.sqrt(np.mean(samples**2)))
        peak = float(np.max(np.abs(samples)))
        assert channels == 1 and rate in {24000, 44100, 48000}
        assert duration >= 0.2 and rms > 0.0001 and peak > 0.001, "Silent/empty audio"
        return {
            "engine": engine,
            "repo": repo,
            "status": "pass",
            "duration_seconds": round(duration, 3),
            "sample_rate": rate,
            "rms": round(rms, 6),
            "peak": round(peak, 6),
            "clipping_fraction": float(np.mean(np.abs(samples) > 0.999)),
            "load_seconds": round(load_seconds, 2),
            "stream_chunks": len(chunks),
            "stats": stats,
            "audio_file": str(path.relative_to(ROOT)),
            "text": body["text"],
        }

    try:
        result = asyncio.run(render())
    except Exception:
        result = {
            "engine": engine,
            "repo": repo,
            "status": "fail",
            "error": traceback.format_exc(),
        }
    finally:
        app._executor.shutdown()
    (output / (name_for(repo) + ".json")).write_text(json.dumps(result, indent=2))
    print(json.dumps(result), flush=True)
    return result["status"] == "pass"


def checkpoint_ready(record):
    from config import HF_CACHE_DIR, MODEL_VOLUME
    from extra_engines import REQUIRED
    import model_manager

    cache = HF_CACHE_DIR
    if MODEL_VOLUME and record["repo"] in REQUIRED:
        cache = model_manager.external_cache(MODEL_VOLUME)
        if not cache:
            return False
    path = (
        cache
        / ("models--" + record["repo"].replace("/", "--"))
        / "snapshots"
        / record["revision"]
    )
    return (
        all((path / item["file"]).is_file() for item in record["weights"])
        and (path / "config.json").is_file()
    )


def main():
    args = arguments()
    args.output.mkdir(parents=True, exist_ok=True)
    if args.worker:
        return 0 if run_worker(*args.worker, args.output) else 1
    active_models = {(engine, model["id"]) for engine, config in ENGINES.items() for model in config["models"]}
    records = [r for r in json.loads(args.audit.read_text()) if (r["engine"], r["repo"]) in active_models]
    records = [
        r
        for r in records
        if not args.only or args.only in r["repo"] or args.only == r["engine"]
    ]
    records.sort(
        key=lambda r: (
            r["repo"] != ENGINES["kokoro"]["default_model"],
            r["repo"],
        )
    )
    results = []
    pending = list(records)
    deadline = time.monotonic() + args.wait_seconds
    while pending and time.monotonic() < deadline:
        ready = next((r for r in pending if checkpoint_ready(r)), None)
        if ready is None:
            time.sleep(2)
            continue
        if ready["engine"] != "kokoro" and not (args.output / "reference.wav").exists():
            # A filtered run can reuse the reference created by the full run.
            raise RuntimeError(
                "Run the default Kokoro checkpoint first to create reference.wav"
            )
        pending.remove(ready)
        repo, engine = ready["repo"], ready["engine"]
        print("TESTING", engine, repo, flush=True)
        log = args.output / (name_for(repo) + ".log")
        try:
            with log.open("w") as handle:
                process = subprocess.run(
                    [
                        sys.executable,
                        str(Path(__file__).resolve()),
                        "--worker",
                        engine,
                        repo,
                        "--output",
                        str(args.output),
                    ],
                    cwd=ROOT,
                    env={**os.environ, "HF_HUB_OFFLINE": "1"},
                    stdout=handle,
                    stderr=subprocess.STDOUT,
                    timeout=240,
                )
            result_file = args.output / (name_for(repo) + ".json")
            result = (
                json.loads(result_file.read_text())
                if result_file.exists()
                else {
                    "engine": engine,
                    "repo": repo,
                    "status": "fail",
                    "error": f"Worker exit {process.returncode}; see {log}",
                }
            )
        except subprocess.TimeoutExpired:
            result = {
                "engine": engine,
                "repo": repo,
                "status": "fail",
                "error": "Inference exceeded 240 seconds",
            }
        result["revision"] = ready["revision"]
        results.append(result)
        print(
            result["status"].upper(),
            repo,
            result.get("duration_seconds"),
            result.get("error", "").splitlines()[-1:] or "",
            flush=True,
        )
        args.report.write_text(
            json.dumps(
                {
                    "date": "2026-11-03",
                    "scope": "Real inference for every catalog checkpoint; structural WAV checks, not perceptual quality scoring",
                    "results": results,
                    "pending": [r["repo"] for r in pending],
                },
                indent=2,
            )
        )
    return int(bool(pending) or any(r["status"] != "pass" for r in results))


if __name__ == "__main__":
    raise SystemExit(main())
