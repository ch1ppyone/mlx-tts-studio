"""Optional Dia2 Swift runner. Native work is isolated and cancellable."""

import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import time

from config import APP_DIR, TEMP_DIR

DEFAULT_BINARY = APP_DIR.parent / "native/dia2/.build/release/studio-dia2"


def runtime_binary() -> Path:
    return Path(os.environ.get("MLX_TTS_DIA2_BINARY", str(DEFAULT_BINARY))).expanduser()


class Dia2Runtime:
    sample_rate = 24000

    def __init__(self, weights: Path):
        self.weights = weights
        self.binary = runtime_binary()
        if not self.binary.is_file():
            raise RuntimeError(
                "Dia2 runtime is not installed. Run bash install-dia2.sh."
            )
        if not all(
            (weights / file).is_file()
            for file in ("model.safetensors", "mimi.safetensors", "config.json")
        ):
            raise RuntimeError("Dia2 checkpoint is incomplete")

    def generate_wav(
        self,
        body: dict,
        reference: str | None,
        transcript: str | None,
        cancel: threading.Event | None = None,
    ):
        with tempfile.TemporaryDirectory(
            prefix="studio-dia2-", dir=TEMP_DIR or None
        ) as temporary:
            root = Path(temporary)
            wav_path = root / "result.wav"
            request = {
                "weights": str(self.weights),
                "text": body["text"],
                "output": str(wav_path),
                "seed": body.get("seed", 7),
                "maxDuration": body.get("max_duration", 120),
            }
            if reference:
                request.update(referenceAudio=reference, referenceText=transcript)
            with (root / "runtime.log").open("w+") as log:
                process = subprocess.Popen(
                    [str(self.binary)],
                    stdin=subprocess.PIPE,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    text=True,
                )
                try:
                    process.stdin.write(json.dumps(request))
                    process.stdin.close()
                    while process.poll() is None:
                        if cancel and cancel.is_set():
                            raise InterruptedError("Cancelled")
                        time.sleep(0.1)
                    log.seek(0)
                    output = log.read()
                    if process.returncode != 0 or not wav_path.exists():
                        raise RuntimeError("Dia2 failed: " + output[-2000:])
                    info = next(
                        (
                            json.loads(line.removeprefix("TTS_STUDIO_RESULT "))
                            for line in output.splitlines()
                            if line.startswith("TTS_STUDIO_RESULT ")
                        ),
                        None,
                    )
                    if not info:
                        raise RuntimeError("Dia2 returned no generation statistics")
                    wav = wav_path.read_bytes()
                    return wav, {
                        "duration": f"{info['duration']:.2f}",
                        "total": f"{info['seconds']:.1f}s",
                        "rtf": f"{info['duration'] / max(info['seconds'], 0.001):.2f}x",
                        "mem": f"{info['memoryGB']:.2f} GB",
                        "size": f"{len(wav) / 1024 / 1024:.1f} MB",
                    }
                finally:
                    if process.poll() is None:
                        process.terminate()
                        try:
                            process.wait(timeout=3)
                        except subprocess.TimeoutExpired:
                            process.kill()
                            process.wait()
