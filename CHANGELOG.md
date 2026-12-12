# MLX Studio 3.0.0

MLX Studio now runs in a Tauri window or in a browser on Apple Silicon. Both use the same local model cache, recordings and reference library.

## Getting started

Download **MLX-Studio-3.0.0-macos-arm64.zip** and extract the entire folder. Install Xcode Command Line Tools and uv, then run `bash install.sh` in the extracted folder. Open **dist/MLX Studio.app** or run `./run.sh` for the browser. The prebuilt launcher is ad-hoc signed, without Apple notarization. Keep it in the supplied directory. The Python environment and model weights are installed separately.

## Highlights

- Nine built-in engines and optional native Dia2. New options include Fish S2 Pro, MOSS-TTSD, OmniVoice, Voxtral TTS, Pocket TTS, Chatterbox V3 and VoxCPM2.
- Direct two speakers in the dialogue editor and assign two reference voices with MOSS-TTSD.
- Import text, regenerate individual segments, set pauses and merge to WAV. Replay recordings after a restart.
- Track model downloads in the status bar and choose an external SSD for the five newest engines.
- Switch between English, Russian and Chinese in light or dark mode.

## Upgrading from 2.0

Run `bash install.sh` again after updating the source. The original Dia 1.6B integration has been removed. Install Dia2 separately with `bash install-dia2.sh` on macOS 26+ with the Swift and Metal toolchains. Existing weights and recordings remain in place. Old in-memory audio that was never saved cannot be restored.

[Setup and screenshots](https://github.com/ch1ppyone/mlx-tts-studio/blob/v3.0.0/README.md) · [Инструкция на русском](https://github.com/ch1ppyone/mlx-tts-studio/blob/v3.0.0/docs/ru.md) · [Validation](https://github.com/ch1ppyone/mlx-tts-studio/blob/v3.0.0/reports/validation-3.0.md) · [Changes since 2.0](https://github.com/ch1ppyone/mlx-tts-studio/compare/v2.0.0...v3.0.0)
