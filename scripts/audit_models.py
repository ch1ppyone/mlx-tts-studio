import concurrent.futures
import json
import sys
from pathlib import Path
import httpx

sys.path.insert(0, "app")
from engines import ENGINES
from config import HF_CACHE_DIR, MODEL_VOLUME
from extra_engines import REQUIRED
import model_manager


def inspect(item):
    engine, model = item
    repo = model["id"]
    record = {"engine": engine, "repo": repo}
    try:
        with httpx.Client(timeout=30, follow_redirects=True) as client:
            response = client.get(
                "https://huggingface.co/api/models/" + repo, params={"blobs": "true"}
            )
            record["http_status"] = response.status_code
            response.raise_for_status()
            data = response.json()
        cache = HF_CACHE_DIR
        if MODEL_VOLUME and repo in REQUIRED:
            cache = model_manager.external_cache(MODEL_VOLUME)
        snapshots = []
        if cache:
            root = model_manager.folder(cache, repo)
            snapshots = [p for p in (root / "snapshots").glob("*") if p.is_dir()]
        files = [
            f
            for f in data.get("siblings", [])
            if f["rfilename"].endswith((".safetensors", ".npz"))
        ]
        weights = []
        for file in files:
            matching = any(
                (p / file["rfilename"]).is_file()
                and (p / file["rfilename"]).resolve().name
                == file.get("lfs", {}).get("sha256")
                for p in snapshots
            )
            weights.append(
                {
                    "file": file["rfilename"],
                    "bytes": file.get("size", 0),
                    "sha256": file.get("lfs", {}).get("sha256"),
                    "cached_current": matching,
                }
            )
        record.update(
            revision=data["sha"],
            updated=data.get("lastModified"),
            weight_bytes=sum(f["bytes"] for f in weights),
            cached_current=bool(weights) and all(f["cached_current"] for f in weights),
            weights=weights,
        )
    except Exception as error:
        record["error"] = str(error)
    print(json.dumps({k: v for k, v in record.items() if k != "weights"}), flush=True)
    return record


items = [(engine, model) for engine, cfg in ENGINES.items() for model in cfg["models"]]
with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
    records = list(executor.map(inspect, items))
Path("reports/model-revisions-2026-11-03.json").write_text(
    json.dumps(records, indent=2)
)
print(
    "TOTAL:",
    len(records),
    "valid:",
    sum(r.get("http_status") == 200 for r in records),
    "uncached GB:",
    round(
        sum(r.get("weight_bytes", 0) for r in records if not r.get("cached_current"))
        / 1e9,
        2,
    ),
    flush=True,
)
