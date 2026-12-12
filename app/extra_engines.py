"""MLX Audio adapters with a separate, optional model volume."""

MOSS_CODEC = "OpenMOSS-Team/MOSS-Audio-Tokenizer"
# Payload bytes for the bundled catalog revisions, available offline even
# when another process started the transfer. Unknown revisions use Hub metadata.
REVISION_BYTES = {
    "eccd57bf5c1ebc13cb2f993df867f4e49931a36a": 11_007_889_488,
    "dd85c02adbae551f5bb29ded35ee60ccdfb90927": 8_037_603_763,
    "cbf71d5f6657bbc3f4bc02f85ee408261225bec7": 240_320_741,
    "0afd55a6da1d3c8207da93ca2769298d5b202ddc": 16_726_957_981,
    "3cd226ba2947efa357ef453bcad111b6eafba782": 7_098_616_442,
    "6119f7072580cc30c3cbdf496269216b03ad9742": 2_042_320_520,
}
POCKET_VOICES = "alba marius javert jean fantine cosette eponine azelma".split()
VOXTRAL_VOICES = (
    "casual_male casual_female cheerful_female neutral_male neutral_female "
    "fr_male fr_female es_male es_female de_male de_female it_male it_female "
    "pt_male pt_female nl_male nl_female ar_male hi_male hi_female"
).split()
LANGUAGES = {
    "ru": "Русский",
    "en": "English",
    "zh": "中文",
    "ja": "日本語",
    "de": "Deutsch",
    "fr": "Français",
    "es": "Español",
    "ko": "한국어",
    "ar": "العربية",
    "pt": "Português",
    "it": "Italiano",
    "pl": "Polski",
    "nl": "Nederlands",
    "tr": "Türkçe",
    "hi": "हिन्दी",
}


def engine(
    label,
    repo,
    variant,
    runtime,
    *,
    params=None,
    voices=(),
    ref=False,
    style=False,
    dialogue=False,
    stream=False,
    languages=(),
    select=False,
    required=(),
    dependencies=(),
):
    voices = [
        {
            "id": v,
            "label": v.replace("_", " ").title(),
            "lang": v[:2] if v[2:3] == "_" else "en",
        }
        for v in voices
    ]
    return {
        "label": label,
        "description": label,
        "runtime": runtime,
        "default_model": repo,
        "model_card": f"https://huggingface.co/{repo}",
        "models": [{"id": repo, "label": variant, "tags": ["recommended"]}],
        "params": list(params or {}),
        "default_params": params or {},
        "voices": voices,
        "default_voice": voices[0]["id"] if voices else "",
        "languages": [{"id": k, "label": LANGUAGES[k]} for k in languages],
        "default_language": languages[0] if select else None,
        "features": (["voice_cloning"] if ref else [])
        + (["dialogue"] if dialogue else []),
        "capabilities": {
            "preview": False,
            "voice_override": False,
            "instruct": style,
            "emotion": False,
            "language_select": select,
            "voice_filter": len(voices) > 10,
            "dialogue_mode": dialogue,
            "dialogue_editor": dialogue,
            "ref_audio": ref,
            "streaming": stream,
        },
        "required_files": ["config.json", *required],
        "dependencies": list(dependencies),
    }


EXTRA_ENGINES = {
    "fish": engine(
        "Fish S2 Pro",
        "mlx-community/fish-audio-s2-pro-bf16",
        "S2 Pro · bf16",
        "fish_qwen3_omni",
        ref=True,
        style=True,
        stream=True,
        params=dict(speed=1.0, temperature=0.7, top_p=0.7, top_k=30, max_tokens=1024),
        required=[
            "model.safetensors.index.json",
            "codec.safetensors",
            "tokenizer.json",
        ],
    ),
    "moss": engine(
        "MOSS-TTSD",
        "OpenMOSS-Team/MOSS-TTSD-v1.0",
        "TTSD v1.0 · 8B",
        "moss_tts_delay",
        dialogue=True,
        ref=True,
        params=dict(max_tokens=2048),
        dependencies=[MOSS_CODEC],
        required=["model.safetensors.index.json", "tokenizer.json"],
    ),
    "omnivoice": engine(
        "OmniVoice",
        "mlx-community/OmniVoice-bfloat16",
        "OmniVoice · bf16",
        "omnivoice",
        ref=True,
        style=True,
        select=True,
        languages="ru en zh ja de fr es ko ar pt it pl nl tr".split(),
        required=[
            "model.safetensors",
            "audio_tokenizer/config.json",
            "audio_tokenizer/model.safetensors",
            "tokenizer.json",
        ],
    ),
    "voxtral": engine(
        "Voxtral TTS",
        "mlx-community/Voxtral-4B-TTS-2603-mlx-bf16",
        "Voxtral 4B · bf16",
        "voxtral_tts",
        voices=VOXTRAL_VOICES,
        stream=True,
        languages="en fr es de it pt nl ar hi".split(),
        params=dict(temperature=0.8, top_k=50, top_p=0.95, max_tokens=4096),
        required=[
            "tekken.json",
            "model-00001-of-00002.safetensors",
            "model-00002-of-00002.safetensors",
            *(f"voice_embedding/{v}.safetensors" for v in VOXTRAL_VOICES),
        ],
    ),
    "pocket": engine(
        "Pocket TTS",
        "mlx-community/pocket-tts",
        "Pocket · 100M",
        "pocket_tts",
        voices=POCKET_VOICES,
        stream=True,
        languages=["en"],
        required=[
            "tokenizer.json",
            "model.safetensors",
            *(f"embeddings/{v}.safetensors" for v in POCKET_VOICES),
        ],
    ),
}

REQUIRED = {
    cfg["default_model"]: cfg["required_files"] for cfg in EXTRA_ENGINES.values()
}
REQUIRED[MOSS_CODEC] = ["config.json", "model.safetensors.index.json"]


def generate_kwargs(engine_id, body):
    engine_config = EXTRA_ENGINES[engine_id]
    options = {k: body.get(k, v) for k, v in engine_config["default_params"].items()}
    if engine_config["voices"]:
        options["voice"] = body.get("voice") or engine_config["default_voice"]
    if engine_config["capabilities"]["streaming"]:
        options["stream"] = bool(body.get("stream"))
    if engine_config["capabilities"]["instruct"] and body.get("instruct"):
        options["instruct"] = body["instruct"]
    if engine_id == "omnivoice":
        options["language"] = body.get("lang_code") or engine_config["default_language"]
    return options
