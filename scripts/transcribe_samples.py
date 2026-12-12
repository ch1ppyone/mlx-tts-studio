"""Offline multilingual ASR diagnostic for validation WAVs, not a listening test."""

import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
from mlx_audio.stt import load
from transformers import WhisperProcessor


def words(text):
    return re.findall(
        r"[^\W_]+", re.sub(r"\[S\d+\]", "", text).lower().replace("ё", "е")
    )


def wer(expected, actual):
    reference, hypothesis = words(expected), words(actual)
    previous = list(range(len(hypothesis) + 1))
    for i, word in enumerate(reference, 1):
        row = [i]
        for j, other in enumerate(hypothesis, 1):
            row.append(
                min(row[-1] + 1, previous[j] + 1, previous[j - 1] + (word != other))
            )
        previous = row
    return round(previous[-1] / max(len(reference), 1), 3)


def snapshot(repo):
    folder = (
        Path.home()
        / ".cache/huggingface/hub"
        / ("models--" + repo.replace("/", "--"))
        / "snapshots"
    )
    return next(path for path in folder.iterdir() if path.is_dir())


model = load(snapshot("mlx-community/whisper-base-mlx"), model_type="whisper")
model._processor = WhisperProcessor.from_pretrained(
    str(snapshot("openai/whisper-base"))
)
report_file = ROOT / "reports/mode-validation-2026-11-03.json"
results = []
for item in json.loads(report_file.read_text())["results"]:
    if item["status"] != "pass" or "audio_file" not in item:
        continue
    result = model.generate(
        str(ROOT / item["audio_file"]), language=item.get("language", "en")
    )
    error_rate = wer(item["text"], result.text)
    record = {
        "case": item["case"],
        "repo": item["repo"],
        "expected": item["text"],
        "transcript": result.text,
        "word_error_rate": error_rate,
        "status": "review" if error_rate > 0.1 else "pass",
    }
    results.append(record)
    print(item["repo"], "WER", error_rate, result.text, flush=True)
(ROOT / "reports/audio-transcripts-2026-11-03.json").write_text(
    json.dumps(
        {
            "scope": "Whisper base multilingual diagnostic; does not assess speaker identity, naturalness, emotion, or multi-speaker separation",
            "results": results,
        },
        indent=2,
    )
)
