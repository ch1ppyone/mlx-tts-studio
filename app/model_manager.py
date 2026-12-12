"""Operations on catalog models in the shared Hugging Face cache."""

from dataclasses import replace
import fcntl
from fnmatch import fnmatch
from pathlib import Path
import shutil

from huggingface_hub import HfApi, scan_cache_dir, snapshot_download
from pydantic import BaseModel, ConfigDict
from typing import Literal
from extra_engines import REQUIRED, REVISION_BYTES


_revision_sizes = REVISION_BYTES.copy()


def _excluded(repo):
    patterns = ["*.py", "images/*", "*.mp4"]
    if repo in REQUIRED:
        patterns.extend(["*.wav", "*.md", ".gitattributes"])
    return patterns


class ModelAction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    model: str
    action: Literal["check", "download", "update", "remove", "unload"]


def folder(cache: Path, repo: str) -> Path:
    return cache / ("models--" + repo.replace("/", "--"))


def external_cache(volume: Path) -> Path | None:
    """Never create a mount point or fall back to another disk."""
    try:
        if volume.is_symlink() or not volume.is_mount():
            return None
        cache = volume
        for part in ("MLX Studio", "huggingface", "hub"):
            cache = cache / part
            if cache.is_symlink() or (
                cache.exists() and cache.stat().st_dev != volume.stat().st_dev
            ):
                return None
        return cache
    except OSError:
        return None


def _downloading(cache, repo, path):
    # Hub keeps lock files after closing them. Check the lock without
    # modifying it or waiting for the download to finish.
    digest = path.name.split(".", 1)[0]
    lock = folder(cache / ".locks", repo) / f"{digest}.lock"
    try:
        with lock.open("rb") as handle:
            fcntl.flock(handle, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    except OSError:
        pass
    return False


def partial_download(cache, repos):
    if not cache:
        return 0, False
    size = 0
    active = False
    for repo in repos:
        for path in (folder(cache, repo) / "blobs").glob("*.incomplete"):
            try:
                if not path.is_symlink():
                    size += path.stat().st_size
                    active = active or _downloading(cache, repo, path)
            except FileNotFoundError:
                continue  # Hugging Face just published the completed file.
    return size, active


def inspect_cache(cache, catalog, snapshot, active, dependencies=lambda repo: ()):
    items = []
    sizes = {}
    totals = {}
    if cache and cache.is_dir():
        for entry in scan_cache_dir(cache_dir=cache).repos:
            if entry.repo_type != "model":
                continue
            sizes[entry.repo_id] = entry.size_on_disk
            # Disk usage for multiple revisions may include old weights.
            if len(entry.revisions) == 1:
                revision = next(iter(entry.revisions)).commit_hash
                totals[entry.repo_id] = _revision_sizes.get(revision)
    for repo in catalog:
        local = snapshot(repo)
        repos = [repo, *dependencies(repo)]
        pending, downloading = partial_download(cache, repos)
        items.append(
            {
                "model": repo,
                "revision": local.name if local else None,
                "disk_bytes": sum(sizes.get(r, 0) for r in repos) + pending,
                "total_bytes": sum(totals[r] for r in repos)
                if all(totals.get(r) for r in repos)
                else None,
                "partial_bytes": pending,
                "downloading": downloading,
                "loaded": active is not None and active[1] == repo,
            }
        )
    if cache is None:
        return {"items": items, "free_bytes": None}
    volume = next(p for p in (cache, *cache.parents) if p.exists())
    return {"items": items, "free_bytes": shutil.disk_usage(volume).free}


def latest(repo):
    info = HfApi().model_info(repo, timeout=15, files_metadata=True)
    if not info.sha:
        raise ValueError("The Hub returned no revision")
    excluded = _excluded(repo)
    sizes = [
        f.size for f in info.siblings or []
        if not any(fnmatch(f.rfilename, mask) for mask in excluded)
    ]
    size = sum(sizes) if all(s is not None for s in sizes) else 0
    if size:
        _revision_sizes[info.sha] = size
    return {"revision": info.sha, "bytes": size}


def install(cache, repo, valid):
    if folder(cache, repo).is_symlink():
        raise ValueError("Cannot modify a linked cache directory")
    revision = latest(repo)["revision"]
    path = Path(
        snapshot_download(
            repo,
            revision=revision,
            cache_dir=cache,
            max_workers=4,
            ignore_patterns=_excluded(repo),
        )
    )
    if path.name != revision or not valid(path) or not (path / "config.json").is_file():
        raise ValueError("Incomplete checkpoint")
    # Prefer the verified revision even if another snapshot has a newer mtime.
    pointer = path.parent.parent / "refs" / "main"
    pointer.parent.mkdir(exist_ok=True)
    temporary = pointer.with_suffix(".studio-tmp")
    temporary.write_text(revision)
    temporary.replace(pointer)
    return {"revision": revision}


def remove(cache, repo):
    expected = folder(cache, repo)
    if expected.is_symlink() or not expected.is_dir():
        raise ValueError("No removable model cache")
    info = scan_cache_dir(cache_dir=cache)
    entry = next(
        (r for r in info.repos if r.repo_type == "model" and r.repo_id == repo), None
    )
    if not entry or entry.repo_path.resolve() != expected.resolve():
        raise ValueError("Cannot verify cache contents")
    # Scope the Hub deletion strategy to this repository, including when two
    # repositories happen to share a commit hash.
    scoped = replace(info, repos=frozenset([entry]))
    strategy = scoped.delete_revisions(*(r.commit_hash for r in entry.revisions))
    if strategy.repos != {entry.repo_path}:
        raise ValueError("Unexpected deletion plan")
    strategy.execute()
    if expected.exists():
        raise ValueError("Could not remove the cached model")
    return {"removed": True}
