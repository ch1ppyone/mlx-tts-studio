# MLX Studio 3.0.1

Listen to a line, drag across its waveform to check a word, then download just that segment as a WAV.

- Segments, History and reference previews now share a compact player in light and dark themes. It shows elapsed time and duration, with mute and volume controls.
- Starting another recording pauses the previous one. Regenerating a segment replaces its waveform and resets its position.
- Waveforms load when clips come into view. Recordings over three minutes use a seek bar to keep memory use down.

![Segment playback in MLX Studio](https://raw.githubusercontent.com/ch1ppyone/mlx-tts-studio/v3.0.1/assets/segments.jpg)

## Install on Apple Silicon

Open **MLX-Studio-3.0.1-macos-arm64.dmg**, drag **MLX Studio** into Applications and eject the disk image. Quit the old version before replacing it. The app includes Python 3.11 and MLX. Model weights and the optional Dia2 runtime are separate. Existing recordings and weights stay in place.

The app is ad-hoc signed and has no Apple notarization. See the [source build instructions](https://github.com/ch1ppyone/mlx-tts-studio/blob/v3.0.1/README.md) if macOS blocks it.

[Инструкция на русском](https://github.com/ch1ppyone/mlx-tts-studio/blob/v3.0.1/docs/ru.md) · [Changes since 3.0.0](https://github.com/ch1ppyone/mlx-tts-studio/compare/v3.0.0...v3.0.1)

# MLX Studio 3.0.0

MLX Studio now runs in a Tauri window or in a browser on Apple Silicon. Both use the same local model cache, recordings and reference library.

## Getting started

Open **MLX-Studio-3.0.0-macos-arm64.dmg**, drag **MLX Studio** into Applications and eject the disk image. The app includes Python 3.11 and MLX. Install your first voice engine from **Models**. Weights and the optional Dia2 Swift runtime are separate downloads. The app is ad-hoc signed without Apple notarization. A source build is available if macOS blocks it.

## Highlights

- Nine built-in engines and optional native Dia2. New options include Fish S2 Pro, MOSS-TTSD, OmniVoice, Voxtral TTS, Pocket TTS, Chatterbox V3 and VoxCPM2.
- Direct two speakers in the dialogue editor and assign two reference voices with MOSS-TTSD.
- Import text, regenerate individual segments, set pauses and merge to WAV. Replay recordings after a restart.
- Track model downloads in the status bar and choose an external SSD for the five newest engines.
- Switch between English, Russian and Chinese in light or dark mode.

## Upgrading from 2.0

Run `bash install.sh` again after updating the source. The original Dia 1.6B integration has been removed. Install Dia2 separately with `bash install-dia2.sh` on macOS 26+ with the Swift and Metal toolchains. Existing weights and recordings remain in place. Old in-memory audio that was never saved cannot be restored.

[Setup and screenshots](https://github.com/ch1ppyone/mlx-tts-studio/blob/v3.0.0/README.md) · [Инструкция на русском](https://github.com/ch1ppyone/mlx-tts-studio/blob/v3.0.0/docs/ru.md) · [Validation](https://github.com/ch1ppyone/mlx-tts-studio/blob/v3.0.0/reports/validation-3.0.md) · [Changes since 2.0](https://github.com/ch1ppyone/mlx-tts-studio/compare/v2.0.0...v3.0.0)
