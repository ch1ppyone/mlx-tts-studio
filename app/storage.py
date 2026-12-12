"""Persistent generated audio and history, with atomic file publication."""

import json
import re
import sqlite3
import time
import uuid
import wave
from typing import Annotated
from pydantic import BaseModel, Field, ConfigDict
from contextlib import closing
from pathlib import Path


class MergeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ids: list[Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]] = Field(min_length=1, max_length=1000)
    pause_ms: int = Field(default=250, ge=0, le=3000)


class AudioLibrary:
    def __init__(self, directory: Path):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.database = self.directory / "library.sqlite3"
        with closing(self._connect()) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS audio (
                id TEXT PRIMARY KEY, created_at REAL NOT NULL,
                settings TEXT NOT NULL, stats TEXT NOT NULL
            )""")

    def _connect(self):
        return sqlite3.connect(self.database, timeout=15)

    def path(self, audio_id: str) -> Path | None:
        if not re.fullmatch(r"[a-f0-9]{16,32}", audio_id):
            return None
        path = self.directory / f"{audio_id}.wav"
        return path if path.is_file() else None

    def save(self, wav: bytes, settings: dict, stats: dict) -> str:
        return self._publish(lambda path: path.write_bytes(wav), settings, stats)

    def merge(self, request: MergeRequest) -> dict:
        with closing(self._connect()) as db:
            rows = [
                db.execute("SELECT settings FROM audio WHERE id = ?", (key,)).fetchone()
                for key in request.ids
            ]
        if not all(rows):
            raise FileNotFoundError("Missing clip")
        parts = [json.loads(row[0]) for row in rows]
        settings = parts[0].copy()
        if any((p["engine"], p["model"]) != (settings["engine"], settings["model"]) for p in parts):
            raise ValueError("Choose clips from the same model")
        settings.update(text="\n".join(p["text"] for p in parts), parts=request.ids, pause_ms=request.pause_ms)
        stats = {"clips": len(parts)}

        def write(path):
            frames = 0
            rate = None
            with wave.open(str(path), "wb") as target:
                target.setnchannels(1)
                target.setsampwidth(2)
                for index, key in enumerate(request.ids):
                    source = self.path(key)
                    if source is None:
                        raise FileNotFoundError("Missing clip")
                    with wave.open(str(source), "rb") as clip:
                        if rate is None:
                            rate = clip.getframerate()
                            target.setframerate(rate)
                        if (clip.getnchannels(), clip.getsampwidth(), clip.getframerate()) != (1, 2, rate):
                            raise ValueError("Incompatible audio format")
                        gap = round(rate * request.pause_ms / 1000) if index else 0
                        frames += gap + clip.getnframes()
                        if frames > rate * 4 * 3600 or frames * 2 > 2_000_000_000:
                            raise ValueError("Split this recording into shorter chapters")
                        if gap:
                            target.writeframesraw(bytes(gap * 2))
                        remaining = clip.getnframes()
                        while remaining:
                            data = clip.readframes(min(remaining, 65536))
                            if len(data) < 2:
                                raise ValueError("Incomplete audio file")
                            target.writeframesraw(data)
                            remaining -= len(data) // 2
            stats.update(duration=f"{frames / rate:.2f}", size=f"{path.stat().st_size / 1048576:.1f} MB")

        audio_id = self._publish(write, settings, stats)
        return {"id": audio_id, "settings": settings, "stats": stats}

    def _publish(self, write, settings, stats):
        audio_id = uuid.uuid4().hex
        path = self.directory / f"{audio_id}.wav"
        temporary = path.with_suffix(".tmp")
        try:
            write(temporary)
            temporary.replace(path)
            with closing(self._connect()) as db, db:
                db.execute(
                    "INSERT INTO audio VALUES (?, ?, ?, ?)",
                    (
                        audio_id,
                        time.time(),
                        json.dumps(settings),
                        json.dumps(stats),
                    ),
                )
        except BaseException:
            temporary.unlink(missing_ok=True)
            path.unlink(missing_ok=True)
            raise
        return audio_id

    def history(
        self, engine: str | None = None, model: str | None = None
    ) -> list[dict]:
        with closing(self._connect()) as db:
            terms, values = [], []
            for key, value in (("engine", engine), ("model", model)):
                if value is not None:
                    terms.append(f"json_extract(settings, '$.{key}') = ?")
                    values.append(value)
            where = " WHERE " + " AND ".join(terms) if terms else ""
            rows = db.execute(
                "SELECT id, created_at, settings, stats FROM audio" + where + " ORDER BY created_at DESC", values
            ).fetchall()
        items = []
        for audio_id, created_at, settings_json, stats_json in rows:
            settings = json.loads(settings_json)
            items.append(
                {
                    "id": audio_id,
                    "available": self.path(audio_id) is not None,
                    "ts": int(created_at * 1000),
                    "settings": settings,
                    "stats": json.loads(stats_json),
                }
            )
        return items

    def delete(self, audio_id: str) -> None:
        path = self.path(audio_id)
        with closing(self._connect()) as db, db:
            db.execute("DELETE FROM audio WHERE id = ?", (audio_id,))
        if path:
            path.unlink(missing_ok=True)

    def count(self) -> int:
        with closing(self._connect()) as db:
            return db.execute("SELECT COUNT(*) FROM audio").fetchone()[0]
