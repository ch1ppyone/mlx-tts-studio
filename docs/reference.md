# MLX Studio reference

[Back to the quick start](../README.md)

## Reference library

Upload or record a clean single-speaker sample, preferably 5–15 seconds. Supported extensions: WAV, MP3, M4A, MP4, WebM, OGG, FLAC, AAC. Full preprocessing uses `ffmpeg` and `ffprobe` to convert to mono, resample, trim silence, and normalize volume. Denoise and high-pass cleanup are optional. The UI reports clipping, silence, volume, and duration warnings.

References are kept separately from generated audio. Renaming or deleting a reference does not delete previously generated WAV files.

## History and storage

- Audio and history: `~/.mlx-tts-studio/audio/` (WAV files + `library.sqlite3`).
- Reference library: `~/.mlx-tts-studio/refs/`.
- Model cache: `~/.cache/huggingface/hub/`, respecting `HF_HOME` and `HUGGINGFACE_HUB_CACHE`.
- Drafts and preferences: browser `localStorage`, scoped to the app's origin.

History is scoped to the selected engine and model. Deleting a history entry removes its saved audio; clearing history removes only the current model's results. Generated files are retained until explicitly deleted; monitor disk usage for long recordings. Back up the audio directory to preserve both recordings and metadata.

Old browser history is retained where possible. Audio lost by the old in-memory server cannot be recovered. The former `MLX_TTS_AUDIO_TTL` and `MLX_TTS_MAX_AUDIO` settings no longer expire generated files.

## Configuration

The DMG app loads `~/.mlx-tts-studio/.env`. For source installations, copy `.env.example` to `.env` in the project root. The app reads it regardless of the launch working directory. Exported environment variables take precedence.

| Variable | Default | Purpose |
|---|---|---|
| `MLX_TTS_HOST` | `127.0.0.1` | Bind address; use `0.0.0.0` explicitly for LAN access |
| `MLX_TTS_PORT` | `7860` | First port to try |
| `MLX_TTS_PORT_RANGE` | `10` | Number of ports to try |
| `MLX_TTS_MODEL_VOLUME` | unset | Mount point for Fish, MOSS, OmniVoice, Voxtral and Pocket |
| `MLX_TTS_DIA2_BINARY` | local Swift build | Override the Dia2 executable |
| `MLX_TTS_AUDIO_DIR` | `~/.mlx-tts-studio/audio` | Persistent generated audio and history |
| `MLX_TTS_REF_DIR` | `~/.mlx-tts-studio/refs` | Reference library |
| `MLX_TTS_MAX_UPLOAD_MB` | `50` | Maximum reference size in MiB |
| `MLX_TTS_MAX_PENDING_JOBS` | `8` | Maximum queued + running generation jobs |
| `MLX_TTS_GENERATION_TIMEOUT` | `600` | Queue + generation timeout, seconds |
| `MLX_TTS_PREVIEW_TEXT` | English greeting | Voice preview text |
| `MLX_TTS_NO_BROWSER` | unset | Set to `1` to disable browser auto-open |
| `MLX_TTS_TEMP_DIR` | system default | Audio preprocessing temp directory |

The server has no account authentication. LAN access should be limited to a trusted network. Cross-origin API access is disabled by default.

## API

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/health` | Version and uptime |
| GET | `/api/config` | Engine registry and parameter definitions |
| GET | `/api/status` | Loaded model, system info, storage counts |
| GET | `/api/models` | Model revisions, sizes and available space |
| POST | `/api/models` | Local model management with the `X-Studio-Action: models` header |
| POST | `/api/merge` | Assemble saved clips by ID with a pause in milliseconds |
| GET | `/api/cache-status` | Model cache state |
| POST | `/api/cache-open` | Open a cached model folder in Finder |
| POST | `/api/upload-ref` | Upload and preprocess reference audio |
| GET | `/api/ref/list` | Reference library |
| GET | `/api/ref/{id}/meta` | Reference metadata |
| POST | `/api/ref/{id}/preprocess` | Reprocess reference |
| POST | `/api/ref/{id}/rename` | Rename reference |
| GET | `/api/ref/{id}/audio` | Original or processed reference |
| DELETE | `/api/ref/{id}` | Delete reference |
| POST | `/api/preview` | Voice preview; returns 409 while generation is busy |
| POST | `/api/generate` | Generate with SSE status and optional audio chunks |
| POST | `/api/cancel` | Cancel the supplied `job_id` |
| GET | `/api/history?engine=…&model=…` | Persistent history; filters are optional |
| GET / HEAD | `/api/audio/{id}` | Download or check a saved WAV |
| DELETE | `/api/audio/{id}` | Delete saved audio and history metadata |

Try a Kokoro preset after installing the model.

```bash
curl -N http://localhost:7860/api/generate \
  -H 'Content-Type: application/json' \
  -d '{"engine":"kokoro","text":"Hello!","voice":"af_heart","stream":false}'
```

SSE events include `queued`, `downloading`, `loading`, `generating`, `audio_chunk`, `done`, `error`, `cancelled`. Events include `job_id`. `audio_chunk` contains base64 little-endian mono PCM16 in `pcm` and a `sample_rate`; it is emitted only with `stream: true`. `done` contains the saved audio `id` and statistics. Comments keep the connection alive between events.

Send `{"job_id":"…"}` to `/api/cancel`. Cancellation is cooperative: a model may finish its current native generation segment before stopping. A disconnected browser cancels its own job, leaving other jobs unaffected. Reload history before retrying a request that disconnected at completion.

## Development

```bash
uv sync --locked --group dev
uv run --no-sync pytest -q
uv run --no-sync ruff check app scripts tests
node --test tests/frontend.test.mjs
```

Backend: FastAPI + MLX Audio. Frontend: vanilla ES modules, Web Audio API, Canvas. Engine definitions live in `app/engines.py` and `app/extra_engines.py`, input schemas in `app/schemas.py`; persistent storage in `app/storage.py`.

### Building the desktop shell

Run `bash scripts/build-macos.sh` with Rust and Cargo installed. Keep the bundle in `dist/`. The Tauri launcher finds the Python environment and `app/desktop.py` relative to the bundle. Moving the entire project may require running `bash install.sh` again to recreate the virtual environment.

For a release, run `bash scripts/package-macos.sh` from a clean checkout after committing. It packages the tracked app at HEAD, a uv-managed Python 3.11 and locked dependencies in a locally signed arm64 DMG, then prints its SHA-256 digest. The build needs uv, Cargo and Apple's signing tools. Run `node scripts/build-icon.mjs` and `node scripts/build-banner.mjs` with `rsvg-convert` installed to regenerate the artwork.

## Docker

Native macOS is the supported inference environment. The legacy Linux Docker files are experimental: Docker Desktop on macOS does not expose the Metal GPU, and a working MLX CPU backend is not configured or verified by this project. They are not an alternative to the native installation instructions above.
