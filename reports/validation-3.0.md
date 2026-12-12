# MLX Studio 3.0 validation

The five additions were tested on an Apple M4 Max with 48 GB of unified memory. The studio read checkpoints from an external volume in Hugging Face offline mode. SHA-256 verification matched the cache digests for all 42 safetensors files across six repositories, including the MOSS tokenizer.

| Engine | Generated WAV | Additional check |
| --- | --- | --- |
| Pocket TTS | 24 kHz, English | Streaming with Marius |
| OmniVoice | 24 kHz, Russian | Reference conditioning from generated speech |
| Fish S2 Pro | 44.1 kHz, Russian | Streaming with a reference and transcript |
| MOSS-TTSD | 24 kHz, two speakers | Two synthetic references in speaker order |
| Voxtral TTS | 24 kHz, English | Streaming with the casual female preset |

Each standard generation returned a completed event and a readable WAV longer than 250 ms with a PCM16 peak above 100. Streaming checks required at least one nonempty chunk. The five standard generations were repeated after updating the Voxtral tokenizer dependency. The checks verify the audio pipeline. They do not measure intelligibility, acting, speaker similarity or quality across every language and precision.

The [Qwen3-TTS example](../assets/midnight.wav) was rendered from the [script in the screenshot](../assets/studio.jpg). A separate browser run generated three independent segments and merged them with 250 ms pauses. [Earlier validation](validation-2026-11-03.md) covers the original engines and native Dia2. The historical report includes the discontinued Dia 1.6B.
