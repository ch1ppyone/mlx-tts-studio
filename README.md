<p align="center">
  <img src="assets/banner.png" width="100%" alt="MLX Studio — Local speech synthesis for Apple Silicon">
</p>

<p align="center">
  <a href="https://github.com/ch1ppyone/mlx-tts-studio/releases/latest"><strong>Download for Mac</strong></a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#engines">Engines</a> ·
  <a href="docs/reference.md#api">Local API</a> ·
  <a href="docs/ru.md">По-русски</a>
</p>

**Turn a script into a WAV on your Mac.** Choose a voice, direct a two-person conversation or record a short sample to guide a narrator. Listen as speech arrives, redo a single line and keep the takes you like. Inference runs locally. The first setup and model downloads need an internet connection.

[![MLX Studio 3.0 with a Qwen3-TTS narration and its generated waveform](assets/studio.jpg)](assets/studio.jpg)

[Listen to the story in the screenshot · 19.5 s, WAV](assets/midnight.wav) · Qwen3-TTS, Ryan, Storytelling

## Quick start

### Mac app

1. Download **[MLX-Studio-3.0.1-macos-arm64.dmg](https://github.com/ch1ppyone/mlx-tts-studio/releases/download/v3.0.1/MLX-Studio-3.0.1-macos-arm64.dmg)** for an Apple Silicon Mac.
2. Open the disk image, drag **MLX Studio** to **Applications**, eject the image and launch the app.
3. Open **Models** to choose your first voice engine. Python 3.11 and MLX are included. Model weights are downloaded separately.

The app is ad-hoc signed without Apple notarization. If macOS blocks launch, you can build from source. FFmpeg is optional for audio conversion and reference cleanup.

### From source

Install Xcode Command Line Tools with `xcode-select --install` if needed. Install [uv](https://docs.astral.sh/uv/) and FFmpeg with `brew install uv ffmpeg` if you use Homebrew.

```bash
git clone https://github.com/ch1ppyone/mlx-tts-studio.git
cd mlx-tts-studio
bash install.sh
./run.sh
```

Open [localhost:7860](http://localhost:7860) or the address printed in Terminal. Stop the browser server with Ctrl+C. To update a clean checkout, run `git pull --ff-only` and `bash install.sh` again. For a local desktop build, install Rust and run `bash scripts/build-macos.sh`.

### Your first recording

1. Open **Models**. Choose **Pocket TTS** for a small English download of about 240 MB, or **OmniVoice** for Russian. To use an external SSD, [configure it first](#external-storage).
2. Click **Download**, then **Choose**. Type a sentence or click **Try an example**.
3. Pick a voice or language and click **Generate**. Replay the result with the waveform player or click **WAV** to export. The recording also appears in **History**.

## Working with scripts

| Two speakers | Longer narration |
| --- | --- |
| [![Dia2 speaker editor in dark mode](assets/dialogue.jpg)](assets/dialogue.jpg) | [![Qwen3-TTS with three generated clips and a merged waveform](assets/segments.jpg)](assets/segments.jpg) |
| Use **Editor** to assign each line to S1 or S2. Switch to **Text** to paste an entire dialogue. | Import TXT or Markdown as plain text. In **Segments**, scrub through a waveform, download a single WAV or regenerate a line. Set the pause before merging. |

Each segment is generated separately, so delivery can vary across cuts. **History** stores the audio and settings. The desktop and browser share recordings and references. Each window keeps its own drafts and preferences.

## Engines

Nine engines are available after setup. [Dia2](#optional-dia2) adds a tenth. Download only the checkpoints you intend to use. The sizes below are on-disk examples, not RAM requirements.

| Engine | Good starting point | Voice input |
| --- | --- | --- |
| [Qwen3-TTS](https://huggingface.co/mlx-community/Qwen3-TTS-12Hz-1.7B-CustomVoice-bf16) | Multilingual narration with emotion and speed controls | CustomVoice presets, Base cloning or VoiceDesign prompts |
| [Kokoro](https://huggingface.co/mlx-community/Kokoro-82M-bf16) | Short previews and quick reads in nine languages | Presets |
| [Chatterbox V3](https://huggingface.co/mlx-community/chatterbox-multilingual-v3) | Expressive multilingual speech | A reference is required |
| [VoxCPM2](https://huggingface.co/mlx-community/VoxCPM2-4bit) | 48 kHz narration with automatic language detection | Text description or optional sample |
| [Dia2](https://huggingface.co/mlx-community/Dia2-2B-bf16) | English dialogue with two speakers | Optional S1 sample with exact transcript |
| [Fish S2 Pro](https://huggingface.co/mlx-community/fish-audio-s2-pro-bf16) · 11.01 GB | Add cues such as `[excited]` to the script | Optional sample and transcript |
| [MOSS-TTSD](https://huggingface.co/OpenMOSS-Team/MOSS-TTSD-v1.0) · 23.83 GB | Multilingual conversations with `[S1]` and `[S2]` | Up to two reference voices |
| [OmniVoice](https://huggingface.co/mlx-community/OmniVoice-bfloat16) · 2.04 GB | Voice design with 14 language choices in Studio | Description or optional sample |
| [Voxtral TTS](https://huggingface.co/mlx-community/Voxtral-4B-TTS-2603-mlx-bf16) · 8.04 GB | Match the voice to one of nine languages | 20 presets |
| [Pocket TTS](https://huggingface.co/mlx-community/pocket-tts) · 240 MB | Lightweight English narration | Eight presets |

Use a clean recording of one speaker, ideally 5–15 seconds, with permission to use their voice. The reference library can trim silence, normalize volume and flag clipping. Prefer a reference in the language you plan to generate.

### Optional Dia2

Install the native [Swift MLX runtime](https://github.com/xocialize/mlx-dia2-tts-swift) on macOS 26+ with Swift 6.2+, Xcode and Apple's Metal compiler. Run `bash install-dia2.sh` from the source checkout and restart Studio. To use the result with the DMG app, set `MLX_TTS_DIA2_BINARY` in `~/.mlx-tts-studio/.env` to the absolute path of `native/dia2/.build/release/studio-dia2` in that checkout. If the compiler is missing, install it with `xcodebuild -downloadComponent MetalToolchain` first.

```text
[S1] Did you hear that sound at the end of the tape?
[S2] The little click? I thought it was the recorder.
[S1] Listen again. Just after the click.
[S2] Oh. Someone is playing the piano.
```

Dia2 returns a complete 24 kHz WAV, up to 120 seconds. Use MOSS-TTSD if you need a separate reference for each speaker. Studio 3 removes the original Dia 1.6B adapter. Existing downloads and recordings are left in place.

## External storage

Before downloading, create or edit `~/.mlx-tts-studio/.env` for the DMG app or `.env` in the project root for source builds. Add the mounted volume and restart Studio. Replace the example with the name of your disk.

```dotenv
MLX_TTS_MODEL_VOLUME=/Volumes/MySSD
```

Fish, MOSS, OmniVoice, Voxtral and Pocket use **MLX Studio/huggingface/hub** on that disk. Together they take about **45.15 GB**, including the [MOSS codec](https://huggingface.co/OpenMOSS-Team/MOSS-Audio-Tokenizer). Other engines keep their usual Hugging Face cache. Existing files stay where they are.

Click **Downloads** in the status bar for transfer speed, sizes and progress. When the disk is disconnected, Studio blocks installation and generation for those five engines. Reconnect it and refresh **Models**. Unload the active model before ejecting the disk.

## More information

- [Settings, storage paths and local API](docs/reference.md) · [Release notes](CHANGELOG.md) · [Build and test](docs/reference.md#development)
- [Validation notes](reports/validation-3.0.md) cover the tested checkpoints, reference modes and limits of the checks.
- [MIT](LICENSE) covers the project code. Each model and codec has its own terms. See the linked model cards before distributing audio or using a model commercially.
