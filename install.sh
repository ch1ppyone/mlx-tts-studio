#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

if [[ "$(uname -s)" != "Darwin" || "$(uname -m)" != "arm64" ]]; then
  echo "MLX TTS Studio requires a native Apple Silicon macOS environment."
  exit 1
fi
if ! xcode-select -p >/dev/null 2>&1; then
  echo "Install Xcode Command Line Tools with: xcode-select --install"
  exit 1
fi
if ! command -v uv >/dev/null 2>&1; then
  echo "Install uv first: brew install uv"
  exit 1
fi

echo "Installing the locked environment (Python 3.11)…"
uv sync --locked --no-dev
uv run --locked --no-sync python -c 'import mlx.core; import mlx_audio; import fastapi; from misaki import en; print("Dependencies OK")'

if [[ "${MLX_TTS_INSTALL_ESPEAK:-0}" == "1" ]] && ! command -v espeak-ng >/dev/null 2>&1; then
  brew install espeak-ng
fi
if ! command -v ffmpeg >/dev/null 2>&1 || ! command -v ffprobe >/dev/null 2>&1; then
  echo "For MP3/M4A and full reference preprocessing: brew install ffmpeg"
fi

echo "Ready. Start with ./run.sh (configuration is read from .env)."
