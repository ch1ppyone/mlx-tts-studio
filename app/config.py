import os
from pathlib import Path
from dotenv import load_dotenv

APP_DIR = Path(__file__).parent
# Keep user settings outside the signed application bundle.
if (APP_DIR.parent / "runtime/bin/python3.11").is_file():
    load_dotenv(Path.home() / ".mlx-tts-studio/.env")
else:
    load_dotenv(APP_DIR.parent / ".env")

VERSION = "3.0.0"

HOST = os.environ.get("MLX_TTS_HOST", "127.0.0.1")
PORT = int(os.environ.get("MLX_TTS_PORT", "7860"))
PORT_RANGE = int(os.environ.get("MLX_TTS_PORT_RANGE", "10"))
TEMP_DIR = os.environ.get("MLX_TTS_TEMP_DIR", "")
PREVIEW_TEXT = os.environ.get(
    "MLX_TTS_PREVIEW_TEXT",
    "Hello! This is a preview of how I sound.",
)
MAX_UPLOAD_BYTES = int(os.environ.get("MLX_TTS_MAX_UPLOAD_MB", "50")) * 1024 * 1024
MAX_PENDING_JOBS = int(os.environ.get("MLX_TTS_MAX_PENDING_JOBS", "8"))
GENERATION_TIMEOUT = int(os.environ.get("MLX_TTS_GENERATION_TIMEOUT", "600"))
AUDIO_DIR = Path(
    os.environ.get("MLX_TTS_AUDIO_DIR", str(Path.home() / ".mlx-tts-studio" / "audio"))
).expanduser()
AUTO_OPEN_BROWSER = os.environ.get("MLX_TTS_NO_BROWSER", "") != "1"

STATIC_DIR = APP_DIR / "static"
REF_DIR = Path(
    os.environ.get(
        "MLX_TTS_REF_DIR",
        str(Path.home() / ".mlx-tts-studio" / "refs"),
    )
).expanduser()

_hf_home = Path(os.environ.get("HF_HOME", str(Path.home() / ".cache" / "huggingface")))
HF_CACHE_DIR = Path(os.environ.get("HUGGINGFACE_HUB_CACHE", str(_hf_home / "hub")))

_volume = os.environ.get("MLX_TTS_MODEL_VOLUME")
MODEL_VOLUME = Path(_volume).expanduser() if _volume else None
