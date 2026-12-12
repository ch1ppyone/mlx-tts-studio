import os
import wave

os.environ["HF_HUB_DISABLE_XET"] = "1"

import asyncio
import base64
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from functools import partial
import io
import json
import mimetypes
import queue as thread_queue
import subprocess
import threading
import time
import uuid
from pathlib import Path
from typing import Optional

import numpy as np
from fastapi import FastAPI, HTTPException, Request, UploadFile, File, Form
from fastapi.responses import FileResponse, HTMLResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from audio_preprocess import (
    build_passthrough_report,
    ffmpeg_available,
    parse_options,
    preprocess_audio,
    probe_audio,
)
from config import (
    HOST,
    PORT,
    PORT_RANGE,
    TEMP_DIR,
    PREVIEW_TEXT,
    APP_DIR,
    STATIC_DIR,
    VERSION,
    HF_CACHE_DIR,
    MODEL_VOLUME,
    AUTO_OPEN_BROWSER,
    REF_DIR,
    AUDIO_DIR,
    MAX_UPLOAD_BYTES,
    MAX_PENDING_JOBS,
    GENERATION_TIMEOUT,
)
from engines import ENGINES, PARAM_DEFS, build_generate_kwargs
from schemas import GenerationRequest, PreviewRequest, CancelRequest
from storage import AudioLibrary, MergeRequest
import model_manager
from extra_engines import EXTRA_ENGINES, MOSS_CODEC, REQUIRED


@asynccontextmanager
async def lifespan(app):
    yield
    for job in _jobs.values():
        job["cancel"].set()
    tasks = (
        [j["task"] for j in list(_jobs.values()) if j["task"]]
        + list(_preview_tasks)
        + list(_cleanup_tasks)
        + list(_maintenance)
    )
    if tasks:
        await asyncio.gather(*tasks, return_exceptions=True)
    _executor.shutdown(wait=True)


app = FastAPI(title="MLX TTS Studio", version=VERSION, lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

_model = None
_model_key: Optional[tuple[str, str]] = None
_gen_lock = asyncio.Lock()
_library = AudioLibrary(AUDIO_DIR)
_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="mlx-inference")
_jobs: dict[str, dict] = {}
_maintenance: set[asyncio.Task] = set()
_ref_dir = str(REF_DIR)
_ref_store: dict[str, dict] = {}
_ref_index_path = os.path.join(_ref_dir, "_refs_index.json")
_preview_cache: dict[str, bytes] = {}
_start_time = time.time()

Path(_ref_dir).mkdir(parents=True, exist_ok=True)


def _cache_for(repo):
    if MODEL_VOLUME is None or repo not in REQUIRED:
        return HF_CACHE_DIR
    return model_manager.external_cache(MODEL_VOLUME)


def _model_cache_state(repo: str) -> str:
    if _cache_for(repo) is None:
        return "offline"
    if _model is not None and _model_key and _model_key[1] == repo:
        return "loaded"
    if _model_cache_snapshot_dir(repo):
        return "cached"
    return "not_cached"


def _system_specs() -> dict:
    cpu = ""
    ram_gb = None
    try:
        if os.uname().sysname == "Darwin":
            proc = subprocess.run(
                ["sysctl", "-n", "machdep.cpu.brand_string"],
                capture_output=True,
                text=True,
            )
            if proc.returncode == 0:
                cpu = proc.stdout.strip()
            mem = subprocess.run(
                ["sysctl", "-n", "hw.memsize"],
                capture_output=True,
                text=True,
            )
            if mem.returncode == 0:
                mem_bytes = int(mem.stdout.strip())
                ram_gb = round(mem_bytes / (1024**3))
    except Exception:
        pass
    return {"cpu": cpu, "ram_gb": ram_gb}


def _model_cache_snapshot_dir(repo: str) -> Optional[Path]:
    cache = _cache_for(repo)
    if cache is None:
        return None
    if repo == EXTRA_ENGINES["moss"]["default_model"] and not _model_cache_snapshot_dir(MOSS_CODEC):
        return None
    snap_dir = model_manager.folder(cache, repo) / "snapshots"
    if not snap_dir.is_dir():
        return None
    try:
        snapshots = [
            p for p in snap_dir.iterdir() if p.is_dir() and _complete(repo, p)
        ]
    except OSError:
        return None
    if not snapshots:
        return None
    try:
        main = (snap_dir.parent / "refs/main").read_text().strip()
    except OSError:
        main = None
    snapshots.sort(key=lambda p: (p.name == main, p.stat().st_mtime), reverse=True)
    return snapshots[0]


def _complete(repo, path):
    return all((path / name).is_file() for name in REQUIRED.get(repo, ())) and _snapshot_has_weights(path)


def _snapshot_has_weights(snapshot: Path) -> bool:
    if "Qwen3-TTS-" in snapshot.parent.parent.name and not (snapshot / "speech_tokenizer/model.safetensors").is_file():
        return False
    if "Dia2-" in snapshot.parent.parent.name:
        return all(
            (snapshot / name).is_file()
            for name in ("model.safetensors", "mimi.safetensors")
        )
    indexes = list(snapshot.glob("*.safetensors.index.json"))
    if indexes:
        try:
            weights = json.loads(indexes[0].read_text())["weight_map"].values()
            return bool(weights) and all(
                (snapshot / name).is_file() for name in weights
            )
        except (OSError, KeyError, ValueError):
            return False
    return any(
        p.is_file()
        for pattern in ("*.safetensors", "*.npz")
        for p in snapshot.glob(pattern)
    )


def _patch_tqdm(pq: thread_queue.Queue, cancel_ev: threading.Event):
    import tqdm.std

    _orig = tqdm.std.tqdm.update

    def _patched(self, n=1):
        if cancel_ev.is_set():
            raise InterruptedError("Cancelled")
        _orig(self, n)
        try:
            total = self.total
            desc = (self.desc or "").strip().rstrip(":")
            log_line = str(self)
            key = desc or str(id(self))
            if total and total > 0:
                pct = int(self.n / total * 100)
                if total > 10_000_000:
                    g = total / 1e9
                    detail = (
                        f"{self.n / 1e9:.2f}/{g:.2f} GB"
                        if g >= 1
                        else f"{self.n / 1e6:.0f}/{total / 1e6:.0f} MB"
                    )
                else:
                    detail = f"{self.n}/{int(total)}"
                if desc:
                    detail = f"{desc} {detail}"
                pq.put_nowait(
                    {"detail": detail, "pct": pct, "log": log_line, "key": key}
                )
            elif log_line.strip():
                pq.put_nowait({"log": log_line, "key": key})
        except Exception:
            pass

    tqdm.std.tqdm.update = _patched
    return lambda: setattr(tqdm.std.tqdm, "update", _orig)


def _unload_sync():
    global _model, _model_key
    if _model is not None:
        _model = _model_key = None
        import mlx.core as mx
        mx.clear_cache()


def _load_model_sync(engine_id: str, repo: str):
    global _model, _model_key
    key = (engine_id, repo)
    if _model is not None and _model_key == key:
        return _model
    _unload_sync()
    from mlx_audio.tts import load

    cached_path = _model_cache_snapshot_dir(repo)
    if engine_id == "dia2":
        from dia2_runtime import Dia2Runtime

        if not cached_path:
            from huggingface_hub import snapshot_download

            cached_path = Path(
                snapshot_download(
                    repo, allow_patterns=["*.safetensors", "*.json", "*.txt"]
                )
            )
        _model = Dia2Runtime(cached_path)
        _model_key = key
        return _model
    if engine_id in EXTRA_ENGINES:
        if cached_path is None:
            raise ValueError(f"Install {repo} in Models first")
        cfg = EXTRA_ENGINES[engine_id]
        _model = load(cached_path, model_type=cfg["runtime"], lazy=engine_id == "moss")
        _model_key = key
        return _model
    runtime_type = {
        "qwen3": "qwen3_tts",
        "kokoro": "kokoro",
        "chatterbox": "chatterbox",
        "voxcpm2": "voxcpm2",
    }[engine_id]
    # Reuse complete weights without a Hub revision lookup on every switch.
    # Explicit architecture also supports older cached configs without model_type.
    _model = load(cached_path or repo, model_type=runtime_type)
    _model_key = key
    return _model


def _generate_sync(
    engine_id: str,
    model,
    body: dict,
    ref_audio_path: str | list[str] | None = None,
    ref_text: Optional[str] = None,
    cancel_event: Optional[threading.Event] = None,
    emit=None,
) -> tuple[bytes, dict]:
    if engine_id == "dia2":
        return model.generate_wav(body, ref_audio_path, ref_text, cancel_event)

    import mlx.core as mx
    from mlx_audio.audio_io import write as audio_write

    mx.reset_peak_memory()
    kw = build_generate_kwargs(engine_id, model, body)
    if engine_id == "moss":
        codec = _model_cache_snapshot_dir(MOSS_CODEC)
        if not codec:
            raise ValueError("MOSS audio tokenizer unavailable")
        kw["audio_tokenizer_source"] = str(codec)

    if engine_id == "moss" and ref_audio_path:
        kw["ref_audio"] = ref_audio_path
    elif ref_audio_path:
        from mlx_audio.utils import load_audio

        normalize = getattr(model, "model_type", "") == "spark"
        kw["ref_audio"] = load_audio(
            ref_audio_path,
            sample_rate=model.sample_rate,
            volume_normalize=normalize,
        )
        if ref_text:
            kw["ref_text"] = ref_text

    t0 = time.time()
    results = model.generate(**kw)

    parts, stats = [], {}
    for r in results:
        if cancel_event and cancel_event.is_set():
            raise InterruptedError("Cancelled")
        parts.append(r.audio)
        if emit and body.get("stream"):
            samples = np.asarray(r.audio, dtype=np.float32).squeeze()
            if samples.ndim > 1:
                samples = samples.mean(axis=-1)
            pcm = (np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes()
            emit(
                {
                    "s": "audio_chunk",
                    "pcm": base64.b64encode(pcm).decode("ascii"),
                    "sample_rate": model.sample_rate,
                }
            )
        try:
            stats = dict(
                duration=str(r.audio_duration),
                rtf=f"{r.real_time_factor:.2f}x",
                proc=f"{r.processing_time_seconds:.2f}s",
                mem=f"{r.peak_memory_usage:.2f} GB",
            )
        except Exception:
            pass

    if not parts:
        raise RuntimeError("Model returned no audio")
    audio = mx.concatenate(parts, axis=0) if len(parts) > 1 else parts[0]
    buf = io.BytesIO()
    audio_write(buf, audio, model.sample_rate, format="wav")
    wav = buf.getvalue()

    duration = audio.shape[0] / model.sample_rate
    stats["duration"] = f"{duration:.2f}"
    stats["rtf"] = f"{duration / max(time.time() - t0, 0.001):.2f}x"
    stats["total"] = f"{time.time() - t0:.1f}s"
    stats["size"] = f"{len(wav) / 1024 / 1024:.1f} MB"
    return wav, stats


async def _inference(function, *args):
    # Model loading, generation and cache disposal always run on the same thread.
    return await asyncio.get_running_loop().run_in_executor(
        _executor, partial(function, *args)
    )


def _evt(data: dict) -> str:
    return f"data: {json.dumps(data)}\n\n"


def _is_safe_ref_id(ref_id: str) -> bool:
    return "/" not in ref_id and "\\" not in ref_id and ".." not in ref_id


def _guess_media_type(path: str) -> str:
    ext = Path(path).suffix.lower()
    if ext == ".m4a":
        return "audio/mp4"
    if ext == ".mp3":
        return "audio/mpeg"
    if ext == ".wav":
        return "audio/wav"
    mt, _ = mimetypes.guess_type(path)
    return mt or "application/octet-stream"


def _serialize_ref(entry: dict) -> dict:
    report = entry.get("preprocess_report") or {}
    display_name = (
        entry.get("display_name") or entry.get("filename") or entry.get("ref_id")
    )
    return {
        "ref_id": entry["ref_id"],
        "filename": entry.get("filename"),
        "display_name": display_name,
        "original_path": entry.get("original_path"),
        "processed_path": entry.get("processed_path"),
        "preprocess_status": entry.get("preprocess_status", "none"),
        "preprocess_options": entry.get("preprocess_options") or {},
        "warnings": report.get("warnings") or [],
        "recommendations": report.get("recommendations") or [],
        "report": report,
        "preview_urls": {
            "original": f"/api/ref/{entry['ref_id']}/audio?variant=original",
            "processed": f"/api/ref/{entry['ref_id']}/audio?variant=processed",
        },
    }


def _get_ref_entry(ref_id: str) -> Optional[dict]:
    entry = _ref_store.get(ref_id)
    if entry:
        return entry
    legacy_path = os.path.join(_ref_dir, ref_id)
    if not os.path.exists(legacy_path):
        return None
    entry = {
        "ref_id": ref_id,
        "filename": ref_id,
        "display_name": ref_id,
        "original_path": legacy_path,
        "processed_path": None,
        "preprocess_status": "none",
        "preprocess_options": {},
        "preprocess_report": {},
        "created_at": time.time(),
    }
    _ref_store[ref_id] = entry
    _save_ref_store()
    return entry


def _active_ref_path(ref_id: str) -> Optional[str]:
    entry = _get_ref_entry(ref_id)
    if not entry:
        return None
    p_processed = entry.get("processed_path")
    if p_processed and os.path.exists(p_processed):
        return p_processed
    p_original = entry.get("original_path")
    if p_original and os.path.exists(p_original):
        return p_original
    return None


def _reference_duration(path: str) -> float:
    try:
        return float(probe_audio(path).duration_sec or 0.0)
    except Exception:
        return 0.0


def _select_ref_for_generate(ref_id: str) -> str:
    entry = _get_ref_entry(ref_id)
    if not entry:
        raise HTTPException(400, "Reference audio file not found — re-upload")
    processed = entry.get("processed_path")
    original = entry.get("original_path")
    candidates: list[tuple[str, float]] = []
    for path in [processed, original]:
        if path and os.path.exists(path):
            candidates.append((path, _reference_duration(path)))
    if not candidates:
        raise HTTPException(400, "Reference audio file not found — re-upload")
    valid = [item for item in candidates if item[1] >= 0.35]
    if valid:
        return valid[0][0]
    longest = max(candidates, key=lambda x: x[1])
    if longest[1] > 0:
        return longest[0]
    raise HTTPException(
        400,
        "Reference audio is empty after preprocessing. Re-upload a 5–15s clear sample.",
    )


def _save_ref_store() -> None:
    try:
        payload = {"items": _ref_store}
        tmp_path = _ref_index_path + ".tmp"
        Path(tmp_path).write_text(json.dumps(payload, ensure_ascii=False, indent=2))
        os.replace(tmp_path, _ref_index_path)
    except Exception:
        pass


def _load_ref_store() -> None:
    global _ref_store
    if not os.path.exists(_ref_index_path):
        _ref_store = {}
        return
    try:
        raw = json.loads(Path(_ref_index_path).read_text())
        items = raw.get("items", {})
        if not isinstance(items, dict):
            items = {}
    except Exception:
        _ref_store = {}
        return

    loaded: dict[str, dict] = {}
    for ref_id, entry in items.items():
        if not isinstance(entry, dict):
            continue
        if not _is_safe_ref_id(ref_id):
            continue
        original_path = entry.get("original_path")
        processed_path = entry.get("processed_path")
        if not original_path or not os.path.exists(original_path):
            continue
        if processed_path and not os.path.exists(processed_path):
            processed_path = None
        loaded[ref_id] = {
            "ref_id": ref_id,
            "filename": entry.get("filename") or ref_id,
            "display_name": entry.get("display_name")
            or entry.get("filename")
            or ref_id,
            "original_path": original_path,
            "processed_path": processed_path,
            "preprocess_status": entry.get("preprocess_status", "none"),
            "preprocess_options": entry.get("preprocess_options") or {},
            "preprocess_report": entry.get("preprocess_report") or {},
            "created_at": entry.get("created_at", time.time()),
        }
    _ref_store = loaded


def _process_reference_file(source_path: str, opts) -> tuple[str, str, dict, dict]:
    if ffmpeg_available():
        try:
            out = preprocess_audio(source_path, _ref_dir, opts)
            return out["output_path"], "ready", out["report"], out["options"]
        except Exception as exc:
            fallback = build_passthrough_report(source_path, opts)
            report = fallback["report"]
            warnings = report.get("warnings") or []
            warnings.append(f"Preprocessing failed, using original audio: {exc}")
            report["warnings"] = warnings
            return fallback["output_path"], "degraded", report, fallback["options"]
    fallback = build_passthrough_report(source_path, opts)
    return fallback["output_path"], "degraded", fallback["report"], fallback["options"]


_load_ref_store()


@app.get("/", response_class=HTMLResponse)
async def index():
    return (APP_DIR / "index.html").read_text()


@app.get("/logo.png")
async def logo():
    p = APP_DIR / "logo.png"
    if not p.exists():
        raise HTTPException(404)
    return Response(content=p.read_bytes(), media_type="image/png")


@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "version": VERSION,
        "uptime": round(time.time() - _start_time),
    }


@app.get("/api/config")
async def config():
    return {"engines": ENGINES, "params": PARAM_DEFS}


@app.get("/api/status")
async def status():
    loaded = None
    if _model_key:
        loaded = {"engine": _model_key[0], "model": _model_key[1]}
    return {
        "model_loaded": loaded,
        "version": VERSION,
        "cache_dir": str(HF_CACHE_DIR),
        "model_volume": str(MODEL_VOLUME) if MODEL_VOLUME else None,
        "ref_dir": _ref_dir,
        "preview_count": len(_preview_cache),
        "audio_count": _library.count(),
        "audio_dir": str(AUDIO_DIR),
        "pending_jobs": len(_jobs),
        "system": _system_specs(),
    }


@app.get("/api/cache-status")
async def cache_status():
    result = {}
    for eng in ENGINES.values():
        for m in eng["models"]:
            result[m["id"]] = _model_cache_state(m["id"])
    return result


_catalog = {m["id"]: engine for engine, cfg in ENGINES.items() for m in cfg["models"]}


def _dependencies(repo):
    return ENGINES[_catalog[repo]].get("dependencies", ())


def _install_model(repo):
    for item in [*_dependencies(repo), repo]:
        cache = _cache_for(item)
        if cache is None:
            raise ValueError(f"Connect {MODEL_VOLUME}")
        result = model_manager.install(cache, item, partial(_complete, item))
    return result


def _inspect_models():
    groups = {}
    for repo in _catalog:
        groups.setdefault(_cache_for(repo), []).append(repo)
    summary = {"items": [], "volumes": {}}
    for cache, repos in groups.items():
        name = MODEL_VOLUME.name if MODEL_VOLUME and cache != HF_CACHE_DIR else "Mac"
        info = model_manager.inspect_cache(cache, repos, _model_cache_snapshot_dir, _model_key, _dependencies)
        summary["volumes"][name] = info["free_bytes"]
        if cache == HF_CACHE_DIR:
            summary["free_bytes"] = info["free_bytes"]
        for item in info["items"]:
            item.update(volume=name, offline=cache is None)
            summary["items"].append(item)
    return summary


@app.get("/api/models")
async def models():
    return await asyncio.to_thread(_inspect_models)


@app.post("/api/models")
async def manage_model(payload: model_manager.ModelAction, request: Request):
    repo, action = payload.model, payload.action
    if repo not in _catalog:
        raise HTTPException(422, "Unknown model")
    if request.headers.get("x-studio-action") != "models":
        raise HTTPException(403, "Use the studio model manager")
    if request.client and request.client.host not in ("127.0.0.1", "::1", "testclient"):
        raise HTTPException(403, "Manage models on this Mac")
    if action == "check":
        try:
            info = await asyncio.to_thread(model_manager.latest, repo)
            for dependency in _dependencies(repo):
                extra = await asyncio.to_thread(model_manager.latest, dependency)
                info["bytes"] += extra["bytes"]
                local = _model_cache_snapshot_dir(dependency)
                info["dependency_update"] = local is None or local.name != extra["revision"]
            return info
        except Exception as exc:
            raise HTTPException(502, str(exc)) from exc

    if action != "unload" and _cache_for(repo) is None:
        raise HTTPException(409, f"Connect {MODEL_VOLUME}")

    async def work():
        async with _gen_lock:
            if _model_key and _model_key[1] == repo:
                await _inference(_unload_sync)
            if action == "unload":
                return {"ok": True}
            if action == "remove":
                for item in [repo, *_dependencies(repo)]:
                    cache = _cache_for(item)
                    if cache is None:
                        raise ValueError(f"Connect {MODEL_VOLUME}")
                    if item != repo and not model_manager.folder(cache, item).exists():
                        continue
                    result = await asyncio.to_thread(model_manager.remove, cache, item)
            else:
                result = await asyncio.to_thread(_install_model, repo)
            _preview_cache.clear()
            return result

    if _gen_lock.locked() or _jobs or _maintenance:
        raise HTTPException(409, "Studio is busy")
    task = asyncio.create_task(work())
    _maintenance.add(task)
    task.add_done_callback(_maintenance.discard)
    try:
        return await asyncio.shield(task)
    except Exception as exc:
        raise HTTPException(502, str(exc)) from exc


@app.post("/api/cache-open")
async def cache_open(request: Request):
    body = await request.json()
    model_id = (body or {}).get("model_id")
    if model_id not in _catalog:
        raise HTTPException(400, "Unknown model")
    target = _model_cache_snapshot_dir(model_id)
    if not target or not target.exists():
        raise HTTPException(404, "Model cache folder not found")
    try:
        subprocess.run(["open", str(target)], check=True)
    except Exception as exc:
        raise HTTPException(500, f"Failed to open Finder: {exc}")
    return {"ok": True, "path": str(target)}


@app.post("/api/upload-ref")
async def upload_ref(
    file: UploadFile = File(...),
    preprocess_options: Optional[str] = Form(None),
):
    ext = (Path(file.filename or "clip.wav").suffix or ".wav").lower()
    if ext not in {".wav", ".mp3", ".m4a", ".mp4", ".webm", ".ogg", ".flac", ".aac"}:
        raise HTTPException(415, "Unsupported audio format")
    ref_id = f"{uuid.uuid4().hex}{ext}"
    fpath = os.path.join(_ref_dir, ref_id)
    try:
        size = 0
        with open(fpath, "wb") as f:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_UPLOAD_BYTES:
                    raise HTTPException(413, "Reference audio exceeds the upload limit")
                f.write(chunk)
        if not size:
            raise HTTPException(400, "Reference audio is empty")
    except BaseException:
        Path(fpath).unlink(missing_ok=True)
        raise
    finally:
        await file.close()

    opts_payload = None
    if preprocess_options:
        try:
            opts_payload = json.loads(preprocess_options)
        except Exception:
            opts_payload = None
    opts = parse_options(opts_payload)

    processed_path, status, report, stored_opts = await asyncio.to_thread(
        _process_reference_file, fpath, opts
    )

    entry = {
        "ref_id": ref_id,
        "filename": file.filename,
        "display_name": file.filename or ref_id,
        "original_path": fpath,
        "processed_path": processed_path,
        "preprocess_status": status,
        "preprocess_options": stored_opts,
        "preprocess_report": report,
        "created_at": time.time(),
    }
    _ref_store[ref_id] = entry
    _save_ref_store()
    return {
        "ref_id": ref_id,
        "filename": file.filename,
        "ref": _serialize_ref(entry),
    }


@app.get("/api/ref/{ref_id}/meta")
async def ref_meta(ref_id: str):
    if not _is_safe_ref_id(ref_id):
        raise HTTPException(400, "Invalid ref_id")
    entry = _get_ref_entry(ref_id)
    if not entry:
        raise HTTPException(404, "Reference audio file not found")
    return {"ok": True, "ref": _serialize_ref(entry)}


@app.get("/api/ref/list")
async def ref_list():
    items: list[dict] = []
    for ref_id, entry in _ref_store.items():
        source = entry.get("original_path")
        if not source or not os.path.exists(source):
            continue
        items.append(
            {
                "ref_id": ref_id,
                "filename": entry.get("filename") or ref_id,
                "display_name": entry.get("display_name")
                or entry.get("filename")
                or ref_id,
                "created_at": entry.get("created_at", 0),
                "preprocess_status": entry.get("preprocess_status", "none"),
            }
        )
    items.sort(key=lambda x: x.get("created_at", 0), reverse=True)
    return {"items": items}


@app.post("/api/ref/{ref_id}/preprocess")
async def reprocess_ref(ref_id: str, request: Request):
    if not _is_safe_ref_id(ref_id):
        raise HTTPException(400, "Invalid ref_id")
    entry = _get_ref_entry(ref_id)
    if not entry:
        raise HTTPException(404, "Reference audio file not found")
    body = await request.json()
    opts = parse_options((body or {}).get("options") or body or {})
    source = entry.get("original_path")
    if not source or not os.path.exists(source):
        raise HTTPException(404, "Original reference audio not found")

    prev_processed = entry.get("processed_path")
    processed_path, status, report, stored_opts = await asyncio.to_thread(
        _process_reference_file, source, opts
    )

    entry["processed_path"] = processed_path
    entry["preprocess_status"] = status
    entry["preprocess_options"] = stored_opts
    entry["preprocess_report"] = report
    _ref_store[ref_id] = entry
    _save_ref_store()

    if (
        prev_processed
        and prev_processed != source
        and prev_processed != processed_path
        and os.path.exists(prev_processed)
    ):
        try:
            os.unlink(prev_processed)
        except OSError:
            pass

    return {"ok": True, "ref": _serialize_ref(entry)}


@app.post("/api/ref/{ref_id}/rename")
async def rename_ref(ref_id: str, request: Request):
    if not _is_safe_ref_id(ref_id):
        raise HTTPException(400, "Invalid ref_id")
    entry = _get_ref_entry(ref_id)
    if not entry:
        raise HTTPException(404, "Reference audio file not found")
    body = await request.json()
    new_name = str((body or {}).get("name") or "").strip()
    if not new_name:
        raise HTTPException(400, "name is required")
    if len(new_name) > 120:
        raise HTTPException(400, "name is too long")
    entry["display_name"] = new_name
    _ref_store[ref_id] = entry
    _save_ref_store()
    return {"ok": True, "ref": _serialize_ref(entry)}


@app.get("/api/ref/{ref_id}/audio")
async def get_ref_audio(ref_id: str, variant: str = "processed"):
    if not _is_safe_ref_id(ref_id):
        raise HTTPException(400, "Invalid ref_id")
    entry = _get_ref_entry(ref_id)
    if not entry:
        raise HTTPException(404, "Reference audio file not found")
    if variant == "original":
        path = entry.get("original_path")
    else:
        path = entry.get("processed_path") or entry.get("original_path")
    if not path or not os.path.exists(path):
        raise HTTPException(404, "Reference audio variant not found")
    data = Path(path).read_bytes()
    return Response(content=data, media_type=_guess_media_type(path))


@app.delete("/api/ref/{ref_id}")
async def delete_ref(ref_id: str):
    if not _is_safe_ref_id(ref_id):
        raise HTTPException(400, "Invalid ref_id")
    entry = _ref_store.pop(ref_id, None)
    if entry:
        original_path = entry.get("original_path")
        processed_path = entry.get("processed_path")
        for p in [processed_path, original_path]:
            if p and os.path.exists(p):
                try:
                    os.unlink(p)
                except OSError:
                    pass
    else:
        p = os.path.join(_ref_dir, ref_id)
        if os.path.exists(p):
            os.unlink(p)
    _save_ref_store()
    return {"ok": True}


@app.post("/api/merge")
async def merge_audio(payload: MergeRequest):
    try:
        return await asyncio.to_thread(_library.merge, payload)
    except FileNotFoundError as exc:
        raise HTTPException(404, "Clip missing. Regenerate it first.") from exc
    except (ValueError, wave.Error, EOFError) as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/history")
async def history(engine: Optional[str] = None, model: Optional[str] = None):
    return {"items": await asyncio.to_thread(_library.history, engine, model)}


@app.delete("/api/audio/{audio_id}")
async def delete_audio(audio_id: str):
    await asyncio.to_thread(_library.delete, audio_id)
    return {"ok": True}


@app.head("/api/audio/{audio_id}")
async def head_audio(audio_id: str):
    path = _library.path(audio_id)
    if not path:
        raise HTTPException(404, "Audio not found")
    return Response(
        headers={
            "Content-Length": str(path.stat().st_size),
            "Content-Type": "audio/wav",
        }
    )


@app.get("/api/audio/{audio_id}")
async def get_audio(audio_id: str):
    path = _library.path(audio_id)
    if not path:
        raise HTTPException(404, "Audio not found")
    return FileResponse(
        path, media_type="audio/wav", filename=f"tts_{audio_id[:8]}.wav"
    )


@app.post("/api/preview")
async def preview_voice(payload: PreviewRequest):
    body = payload.model_dump(exclude_none=True)
    engine_id, repo = payload.engine, payload.model
    eng = ENGINES[engine_id]
    voice = payload.voice or eng.get("default_voice", "")
    cache_key = f"{engine_id}::{repo}::{voice}::{payload.lang_code}"
    if cache_key in _preview_cache:
        return Response(content=_preview_cache[cache_key], media_type="audio/wav")
    if _gen_lock.locked() or _jobs or _maintenance:
        raise HTTPException(409, "Generation is busy. Try preview after it finishes.")

    # A separate task owns the lock even if the preview client disconnects.
    async def work():
        async with _gen_lock:
            model = await _inference(_load_model_sync, engine_id, repo)
            preview_body = {**body, "text": PREVIEW_TEXT, "voice": voice}
            wav, _ = await _inference(_generate_sync, engine_id, model, preview_body)
            if len(_preview_cache) >= 50:
                _preview_cache.pop(next(iter(_preview_cache)))
            _preview_cache[cache_key] = wav
            return wav

    task = asyncio.create_task(work())
    _preview_tasks.add(task)
    task.add_done_callback(_preview_done)
    try:
        wav = await asyncio.shield(task)
        return Response(content=wav, media_type="audio/wav")
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc


_preview_tasks: set[asyncio.Task] = set()


def _preview_done(task):
    _preview_tasks.discard(task)
    if not task.cancelled():
        task.exception()


@app.post("/api/cancel")
async def cancel_generation(payload: CancelRequest):
    job = _jobs.get(payload.job_id)
    if job:
        job["cancel"].set()
    return {"ok": True, "job_id": payload.job_id}


@app.post("/api/generate")
async def generate(payload: GenerationRequest):
    body = payload.model_dump(exclude_none=True)
    engine_id, repo = payload.engine, payload.model
    if engine_id in EXTRA_ENGINES:
        if _cache_for(repo) is None:
            raise HTTPException(409, f"Connect {MODEL_VOLUME}")
        if not _model_cache_snapshot_dir(repo):
            raise HTTPException(409, f"Install {repo} in Models first")
    ref_path = _select_ref_for_generate(payload.ref_id) if payload.ref_id else None
    if payload.ref_id_2:
        ref_path = [ref_path, _select_ref_for_generate(payload.ref_id_2)]
    if _maintenance:
        raise HTTPException(409, "Model maintenance in progress")
    if len(_jobs) >= MAX_PENDING_JOBS:
        raise HTTPException(429, "Generation queue is full")
    job_id = payload.job_id or uuid.uuid4().hex
    if job_id in _jobs:
        raise HTTPException(409, "Job already exists")
    cancel = threading.Event()
    # Bound queued audio chunks; a slow browser cannot grow server memory forever.
    q: asyncio.Queue = asyncio.Queue(maxsize=32)
    loop = asyncio.get_running_loop()
    job = {"cancel": cancel, "task": None}
    _jobs[job_id] = job

    def emit(event):
        if cancel.is_set():
            raise InterruptedError("Cancelled")
        future = asyncio.run_coroutine_threadsafe(q.put(event), loop)
        while True:
            try:
                future.result(timeout=0.25)
                return
            except TimeoutError:
                if cancel.is_set():
                    future.cancel()
                    raise InterruptedError("Cancelled")

    async def work():
        acquired = False
        try:
            while not acquired:
                if cancel.is_set():
                    raise InterruptedError("Cancelled")
                try:
                    await asyncio.wait_for(_gen_lock.acquire(), timeout=0.25)
                    acquired = True
                except asyncio.TimeoutError:
                    continue
            if cancel.is_set():
                raise InterruptedError("Cancelled")
            if _model is not None and _model_key == (engine_id, repo):
                await q.put({"s": "loading", "cached": True})
                model = _model
            else:
                await q.put({"s": "downloading", "detail": "", "pct": 0})
                pq: thread_queue.Queue = thread_queue.Queue(maxsize=128)
                unpatch = _patch_tqdm(pq, cancel)
                try:
                    fut = asyncio.create_task(
                        _inference(_load_model_sync, engine_id, repo)
                    )
                    while not fut.done():
                        await asyncio.sleep(0.3)
                        progress = None
                        while not pq.empty():
                            progress = pq.get_nowait()
                        if progress and not cancel.is_set():
                            await q.put({"s": "downloading", **progress})
                    model = await fut
                finally:
                    unpatch()
            if cancel.is_set():
                raise InterruptedError("Cancelled")
            await q.put({"s": "generating"})
            wav, stats = await _inference(
                _generate_sync,
                engine_id,
                model,
                body,
                ref_path,
                payload.ref_text,
                cancel,
                emit,
            )
            if cancel.is_set():
                raise InterruptedError("Cancelled")
            if stats.get("mem"):
                stats["measured"] = True
            settings = {k: v for k, v in body.items() if k != "job_id"}
            aid = await asyncio.to_thread(_library.save, wav, settings, stats)
            await q.put({"s": "done", "id": aid, "stats": stats})
        except InterruptedError:
            await q.put({"s": "cancelled"})
        except Exception as exc:
            await q.put({"s": "error", "m": str(exc)})
        finally:
            if acquired:
                _gen_lock.release()
            _jobs.pop(job_id, None)

    async def sse():
        # Timeout includes time spent waiting in the queue.
        deadline = loop.time() + GENERATION_TIMEOUT
        task = asyncio.create_task(work())
        job["task"] = task
        try:
            yield _evt({"s": "queued", "job_id": job_id})
            while True:
                remaining = deadline - loop.time()
                if remaining <= 0:
                    cancel.set()
                    yield _evt({"s": "error", "m": "Generation timed out"})
                    break
                try:
                    event = await asyncio.wait_for(q.get(), timeout=min(1, remaining))
                except asyncio.TimeoutError:
                    yield ": heartbeat\n\n"
                    continue
                yield _evt({**event, "job_id": job_id})
                if event["s"] in {"done", "error", "cancelled"}:
                    break
        finally:
            cancel.set()

            # Keep consuming until the worker exits, retaining its model lock.
            # Cancelling to_thread/run_in_executor does not stop native inference.
            async def drain():
                while not task.done():
                    try:
                        await asyncio.wait_for(q.get(), timeout=0.25)
                    except asyncio.TimeoutError:
                        pass
                await task

            cleanup = asyncio.create_task(drain())
            _cleanup_tasks.add(cleanup)
            cleanup.add_done_callback(_cleanup_tasks.discard)

    return StreamingResponse(
        sse(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


_cleanup_tasks: set[asyncio.Task] = set()


def _print_banner(port: int, first_run_hint: bool):
    url = f"http://localhost:{port}"
    W = 48
    print()
    print(f"  \033[1m{'=' * W}\033[0m")
    print(f"  \033[1m  MLX TTS Studio  v{VERSION}\033[0m")
    print(f"  {'=' * W}")
    print()
    print(f"  \033[1mLocal:\033[0m   {url}")
    print(f"  \033[1mCache:\033[0m   {HF_CACHE_DIR}")
    if MODEL_VOLUME:
        print(f"  External models   {model_manager.external_cache(MODEL_VOLUME) or f'{MODEL_VOLUME} (offline)'}")
    print()
    if first_run_hint:
        print("  \033[33mOpen Models to check sizes and install a checkpoint.\033[0m")
        print()
    print("  Press \033[1mCtrl+C\033[0m to stop the server.")
    print(f"  {'=' * W}")
    print()


if __name__ == "__main__":
    import socket
    import webbrowser
    import uvicorn

    any_cached = any(
        _model_cache_state(m["id"]) in {"cached", "loaded"}
        for eng in ENGINES.values()
        for m in eng["models"]
    )

    port = PORT
    for p in range(port, port + PORT_RANGE):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind((HOST, p))
                port = p
                break
            except OSError:
                print(f"  Port {p} busy, trying {p + 1}\u2026")

    _print_banner(port, first_run_hint=not any_cached)

    if AUTO_OPEN_BROWSER:
        threading.Timer(
            1.2, lambda: webbrowser.open(f"http://localhost:{port}")
        ).start()

    uvicorn.run(app, host=HOST, port=port, log_level="warning")
