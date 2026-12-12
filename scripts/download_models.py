"""Download audited immutable checkpoints, reusing identical content across repos."""

import json
import argparse
import os
import hashlib
import time
import shutil
import httpx
from pathlib import Path
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed

os.environ["HF_HUB_DISABLE_XET"] = "1"
from huggingface_hub import hf_hub_download, snapshot_download

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
from config import HF_CACHE_DIR, MODEL_VOLUME
from extra_engines import REQUIRED
import model_manager
from engines import ENGINES

active_models = {(engine, model["id"]) for engine, config in ENGINES.items() for model in config["models"]}
records = [record for record in json.loads((ROOT / "reports/model-revisions-2026-11-03.json").read_text()) if (record["engine"], record["repo"]) in active_models]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--only", default="")
selection = parser.parse_args().only
if selection:
    records = [
        record
        for record in records
        if selection == record["engine"] or selection in record["repo"]
    ]
# Separate mounted storage never participates in local hard-link reuse.
if MODEL_VOLUME:
    for record in records:
        if record["repo"] not in REQUIRED:
            continue
        for repo in [*ENGINES[record["engine"]]["dependencies"], record["repo"]]:
            cache = model_manager.external_cache(MODEL_VOLUME)
            if not cache:
                raise RuntimeError(f"Connect {MODEL_VOLUME}")
            snapshot_download(
                repo,
                cache_dir=cache,
                revision=record["revision"] if repo == record["repo"] else "main",
                ignore_patterns=["*.py", "images/*", "*.mp4"],
            )
    records = [r for r in records if r["repo"] not in REQUIRED]
by_hash = {}
for record in records:
    for weight in record["weights"]:
        by_hash.setdefault(weight["sha256"], []).append((record, weight))
sources = {
    p.name: p
    for p in HF_CACHE_DIR.glob("models--*/blobs/*")
    if p.is_file() and len(p.name) == 64
}


def publish(source, users):
    for record, weight in users:
        root = HF_CACHE_DIR / ("models--" + record["repo"].replace("/", "--"))
        blob = root / "blobs" / weight["sha256"]
        blob.parent.mkdir(parents=True, exist_ok=True)
        if not blob.exists():
            os.link(source, blob)
        target = root / "snapshots" / record["revision"] / weight["file"]
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            target.symlink_to(os.path.relpath(blob, target.parent))


def metadata(record):
    snapshot_download(
        record["repo"],
        revision=record["revision"],
        allow_patterns=["*.json", "*.txt", "*.model", "*.tiktoken", "*.yaml", "*.npy"],
        ignore_patterns=["*.safetensors", "*.npz"],
        max_workers=2,
    )


with ThreadPoolExecutor(max_workers=4) as pool:
    for future in as_completed([pool.submit(metadata, record) for record in records]):
        future.result()

pending = []
for digest, users in by_hash.items():
    if digest in sources:
        publish(sources[digest], users)
        continue

    def progress(spec):
        record, weight = spec
        blobs = (
            HF_CACHE_DIR / ("models--" + record["repo"].replace("/", "--")) / "blobs"
        )
        return max(
            (p.stat().st_size for p in blobs.glob(digest + "*.incomplete")), default=0
        )

    master = max(users, key=progress)
    pending.append((digest, users, master))
print(
    "Unique blobs to download:",
    len(pending),
    "GB:",
    round(sum(master[1]["bytes"] for _, _, master in pending) / 1e9, 2),
    flush=True,
)


def ranged_download(record, weight):
    root = HF_CACHE_DIR / ("models--" + record["repo"].replace("/", "--")) / "blobs"
    root.mkdir(parents=True, exist_ok=True)
    digest = weight["sha256"]
    destination = root / digest
    if destination.exists():
        return destination
    partials = [
        p
        for p in root.glob(digest + "*.incomplete")
        if p.stat().st_size <= weight["bytes"]
    ]
    prefix = max(partials, key=lambda p: p.stat().st_size) if partials else None
    offset = prefix.stat().st_size if prefix else 0
    parts = root / (digest + ".studio-parts")
    parts.mkdir(exist_ok=True)
    size = weight["bytes"]
    chunk_size = 32 * 1024 * 1024
    ranges = [
        (start, min(start + chunk_size, size) - 1)
        for start in range(offset, size, chunk_size)
    ]
    url = f"https://huggingface.co/{record['repo']}/resolve/{record['revision']}/{weight['file']}"
    print(
        "Resuming",
        record["repo"],
        "at",
        round(offset / 1e6),
        "MB;",
        len(ranges),
        "ranges",
        flush=True,
    )

    def chunk(bounds):
        start, end = bounds
        path = parts / f"{start}-{end}"
        if path.exists() and path.stat().st_size == end - start + 1:
            return path
        for attempt in range(5):
            try:
                with httpx.Client(timeout=60, follow_redirects=True) as client:
                    with client.stream(
                        "GET", url, headers={"Range": f"bytes={start}-{end}"}
                    ) as response:
                        response.raise_for_status()
                        expected = f"bytes {start}-{end}/{size}"
                        if (
                            response.status_code != 206
                            or response.headers.get("content-range") != expected
                        ):
                            raise RuntimeError(
                                f"Unexpected range response: {response.status_code} {response.headers.get('content-range')}"
                            )
                        with path.open("wb") as handle:
                            for block in response.iter_bytes(1024 * 1024):
                                handle.write(block)
                if path.stat().st_size != end - start + 1:
                    raise RuntimeError("Incomplete range")
                return path
            except Exception:
                if attempt == 4:
                    raise
                time.sleep(1 + attempt)

    with ThreadPoolExecutor(max_workers=16) as pool:
        for number, future in enumerate(
            as_completed([pool.submit(chunk, bounds) for bounds in ranges]), 1
        ):
            future.result()
            if number % 8 == 0 or number == len(ranges):
                print("Chunks", number, "/", len(ranges), record["repo"], flush=True)
    temporary = root / (digest + ".studio-assembling")
    checksum = hashlib.sha256()
    with temporary.open("wb") as output:
        for source in ([prefix] if prefix else []) + [
            parts / f"{start}-{end}" for start, end in ranges
        ]:
            with source.open("rb") as handle:
                while block := handle.read(8 * 1024 * 1024):
                    output.write(block)
                    checksum.update(block)
    if checksum.hexdigest() != digest or temporary.stat().st_size != size:
        temporary.unlink(missing_ok=True)
        raise RuntimeError("SHA256 verification failed: " + record["repo"])
    temporary.replace(destination)
    shutil.rmtree(parts)
    return destination


def download(job):
    digest, users, (record, weight) = job
    print("Downloading:", record["repo"], weight["file"], flush=True)
    path = ranged_download(record, weight)
    publish(path.resolve(), users)
    print(
        "Ready:", ", ".join(sorted({record["repo"] for record, _ in users})), flush=True
    )


pending.sort(key=lambda job: job[2][1]["bytes"])
for job in pending:
    download(job)
print("All audited checkpoints are cached.", flush=True)
