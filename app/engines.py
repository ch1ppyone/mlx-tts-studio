import os
from extra_engines import EXTRA_ENGINES, generate_kwargs
from pathlib import Path

ENGINES: dict = {
    "qwen3": {
        "label": "Qwen3-TTS",
        "description": "Multilingual TTS with voice cloning, preset speakers, and voice design",
        "icon": "\U0001f3a4",
        "accent_color": "#6366f1",
        "accent_color_dark": "#818cf8",
        "recommended_for": ["studio", "multilingual", "cloning", "voice_design"],
        "models": [
            {"id": "mlx-community/Qwen3-TTS-12Hz-1.7B-CustomVoice-bf16", "label": "1.7B CustomVoice bf16", "tags": ["recommended"]},
            {"id": "mlx-community/Qwen3-TTS-12Hz-1.7B-CustomVoice-8bit", "label": "1.7B CustomVoice 8bit"},
            {"id": "mlx-community/Qwen3-TTS-12Hz-1.7B-CustomVoice-4bit", "label": "1.7B CustomVoice 4bit"},
            {"id": "mlx-community/Qwen3-TTS-12Hz-0.6B-CustomVoice-bf16", "label": "0.6B CustomVoice bf16"},
            {"id": "mlx-community/Qwen3-TTS-12Hz-0.6B-CustomVoice-8bit", "label": "0.6B CustomVoice 8bit"},
            {"id": "mlx-community/Qwen3-TTS-12Hz-1.7B-Base-bf16",        "label": "1.7B Base bf16"},
            {"id": "mlx-community/Qwen3-TTS-12Hz-1.7B-Base-8bit",        "label": "1.7B Base 8bit"},
            {"id": "mlx-community/Qwen3-TTS-12Hz-0.6B-Base-bf16",        "label": "0.6B Base bf16"},
            {"id": "mlx-community/Qwen3-TTS-12Hz-1.7B-VoiceDesign-bf16", "label": "1.7B VoiceDesign bf16"},
            {"id": "mlx-community/Qwen3-TTS-12Hz-1.7B-VoiceDesign-8bit", "label": "1.7B VoiceDesign 8bit"},
        ],
        "voices": [
            {"id": "Vivian",   "label": "Vivian",    "desc": "bright, edgy female",           "lang": "zh"},
            {"id": "Serena",   "label": "Serena",    "desc": "warm, gentle female",           "lang": "zh"},
            {"id": "Uncle_Fu", "label": "Uncle Fu",   "desc": "seasoned, mellow male",         "lang": "zh"},
            {"id": "Dylan",    "label": "Dylan",      "desc": "clear, natural male",           "lang": "zh"},
            {"id": "Eric",     "label": "Eric",       "desc": "lively, husky male",            "lang": "zh"},
            {"id": "Ryan",     "label": "Ryan",       "desc": "dynamic, rhythmic male",        "lang": "en"},
            {"id": "Aiden",    "label": "Aiden",      "desc": "sunny, clear male",             "lang": "en"},
            {"id": "Ono_Anna", "label": "Ono Anna",   "desc": "playful, nimble female",        "lang": "ja"},
            {"id": "Sohee",    "label": "Sohee",      "desc": "warm, emotional female",        "lang": "ko"},
        ],
        "params": ["speed", "temperature", "top_p", "top_k", "repetition_penalty", "max_tokens"],
        "features": ["voice_cloning", "voice_design", "instruct", "emotion"],
        "capabilities": {
            "type_cards": [
                {"id": "CustomVoice", "label_key": "t_custom", "desc_key": "t_custom_d", "shows": ["voices", "emotion"]},
                {"id": "Base",        "label_key": "t_base",   "desc_key": "t_base_d",   "shows": ["ref_audio", "emotion"]},
                {"id": "VoiceDesign", "label_key": "t_design", "desc_key": "t_design_d", "shows": ["voice_design"]},
            ],
            "preview": True,
            "voice_override": True,
            "instruct": True,
            "emotion": True,
            "language_select": True,
            "voice_filter": False,
            "dialogue_mode": False,
            "dialogue_editor": False,
        },
        "default_params": {
            "speed": 1.0,
            "temperature": 0.7,
            "top_p": 0.9,
            "top_k": 50,
            "repetition_penalty": 1.1,
            "max_tokens": 4096,
        },
        "languages": [
            {"id": "auto", "label": "Auto"},
            {"id": "en",   "label": "English"},
            {"id": "zh",   "label": "Chinese"},
            {"id": "ja",   "label": "Japanese"},
            {"id": "ko",   "label": "Korean"},
            {"id": "ru",   "label": "Russian"},
            {"id": "es",   "label": "Spanish"},
            {"id": "fr",   "label": "French"},
            {"id": "de",   "label": "German"},
            {"id": "pt",   "label": "Portuguese"},
            {"id": "it",   "label": "Italian"},
        ],
        "default_model": "mlx-community/Qwen3-TTS-12Hz-1.7B-CustomVoice-bf16",
        "default_voice": "Vivian",
    },

    "kokoro": {
        "label": "Kokoro",
        "description": "Fast, natural-sounding TTS \u2014 82 M params, 50+ voices",
        "icon": "\U0001f343",
        "accent_color": "#f59e0b",
        "accent_color_dark": "#fbbf24",
        "recommended_for": ["fast", "lightweight", "preset_voices"],
        "models": [
            {"id": "mlx-community/Kokoro-82M-bf16", "label": "82M bf16", "tags": ["recommended"]},
            {"id": "mlx-community/Kokoro-82M-8bit", "label": "82M 8bit"},
            {"id": "mlx-community/Kokoro-82M-6bit", "label": "82M 6bit"},
            {"id": "mlx-community/Kokoro-82M-4bit", "label": "82M 4bit"},
        ],
        "voices": [
            {"id": "af_heart",   "label": "Heart",   "desc": "warm female",        "lang": "en", "group": "American Female"},
            {"id": "af_alloy",   "label": "Alloy",   "desc": "balanced female",    "lang": "en", "group": "American Female"},
            {"id": "af_aoede",   "label": "Aoede",   "desc": "melodic female",     "lang": "en", "group": "American Female"},
            {"id": "af_bella",   "label": "Bella",   "desc": "expressive female",  "lang": "en", "group": "American Female"},
            {"id": "af_jessica", "label": "Jessica", "desc": "clear female",       "lang": "en", "group": "American Female"},
            {"id": "af_kore",    "label": "Kore",    "desc": "steady female",      "lang": "en", "group": "American Female"},
            {"id": "af_nicole",  "label": "Nicole",  "desc": "smooth female",      "lang": "en", "group": "American Female"},
            {"id": "af_nova",    "label": "Nova",    "desc": "bright female",      "lang": "en", "group": "American Female"},
            {"id": "af_river",   "label": "River",   "desc": "flowing female",     "lang": "en", "group": "American Female"},
            {"id": "af_sarah",   "label": "Sarah",   "desc": "natural female",     "lang": "en", "group": "American Female"},
            {"id": "af_sky",     "label": "Sky",     "desc": "airy female",        "lang": "en", "group": "American Female"},
            {"id": "am_adam",    "label": "Adam",    "desc": "clear male",         "lang": "en", "group": "American Male"},
            {"id": "am_echo",    "label": "Echo",    "desc": "resonant male",      "lang": "en", "group": "American Male"},
            {"id": "am_eric",    "label": "Eric",    "desc": "steady male",        "lang": "en", "group": "American Male"},
            {"id": "am_fenrir",  "label": "Fenrir",  "desc": "deep male",          "lang": "en", "group": "American Male"},
            {"id": "am_liam",    "label": "Liam",    "desc": "warm male",          "lang": "en", "group": "American Male"},
            {"id": "am_michael", "label": "Michael", "desc": "professional male",  "lang": "en", "group": "American Male"},
            {"id": "am_onyx",    "label": "Onyx",    "desc": "rich male",          "lang": "en", "group": "American Male"},
            {"id": "am_puck",    "label": "Puck",    "desc": "playful male",       "lang": "en", "group": "American Male"},
            {"id": "bf_alice",    "label": "Alice",    "desc": "refined female",   "lang": "en-gb", "group": "British Female"},
            {"id": "bf_emma",     "label": "Emma",     "desc": "warm female",      "lang": "en-gb", "group": "British Female"},
            {"id": "bf_isabella", "label": "Isabella", "desc": "elegant female",   "lang": "en-gb", "group": "British Female"},
            {"id": "bf_lily",     "label": "Lily",     "desc": "gentle female",    "lang": "en-gb", "group": "British Female"},
            {"id": "bm_daniel",  "label": "Daniel",  "desc": "composed male",     "lang": "en-gb", "group": "British Male"},
            {"id": "bm_fable",   "label": "Fable",   "desc": "narrative male",    "lang": "en-gb", "group": "British Male"},
            {"id": "bm_george",  "label": "George",  "desc": "classic male",      "lang": "en-gb", "group": "British Male"},
            {"id": "bm_lewis",   "label": "Lewis",   "desc": "articulate male",   "lang": "en-gb", "group": "British Male"},
            {"id": "ef_dora",  "label": "Dora",  "desc": "female", "lang": "es", "group": "Spanish"},
            {"id": "em_alex",  "label": "Alex",  "desc": "male",   "lang": "es", "group": "Spanish"},
            {"id": "ff_siwis", "label": "Siwis", "desc": "female", "lang": "fr", "group": "French"},
            {"id": "hf_alpha", "label": "Alpha", "desc": "female", "lang": "hi", "group": "Hindi"},
            {"id": "hf_beta",  "label": "Beta",  "desc": "female", "lang": "hi", "group": "Hindi"},
            {"id": "hm_omega", "label": "Omega", "desc": "male",   "lang": "hi", "group": "Hindi"},
            {"id": "hm_psi",   "label": "Psi",   "desc": "male",   "lang": "hi", "group": "Hindi"},
            {"id": "if_sara",   "label": "Sara",   "desc": "female", "lang": "it", "group": "Italian"},
            {"id": "im_nicola", "label": "Nicola", "desc": "male",   "lang": "it", "group": "Italian"},
            {"id": "jf_alpha",      "label": "Alpha",      "desc": "female",             "lang": "ja", "group": "Japanese"},
            {"id": "jf_gongitsune", "label": "Gongitsune", "desc": "storytelling female", "lang": "ja", "group": "Japanese"},
            {"id": "jf_nezumi",     "label": "Nezumi",     "desc": "nimble female",      "lang": "ja", "group": "Japanese"},
            {"id": "jf_tebukuro",   "label": "Tebukuro",   "desc": "warm female",        "lang": "ja", "group": "Japanese"},
            {"id": "jm_kumo",       "label": "Kumo",       "desc": "male",               "lang": "ja", "group": "Japanese"},
            {"id": "pf_dora",  "label": "Dora",  "desc": "female", "lang": "pt", "group": "Portuguese"},
            {"id": "pm_alex",  "label": "Alex",  "desc": "male",   "lang": "pt", "group": "Portuguese"},
            {"id": "zf_xiaobei",  "label": "Xiaobei",  "desc": "female", "lang": "zh", "group": "Chinese"},
            {"id": "zf_xiaoni",   "label": "Xiaoni",   "desc": "female", "lang": "zh", "group": "Chinese"},
            {"id": "zf_xiaoxiao", "label": "Xiaoxiao", "desc": "female", "lang": "zh", "group": "Chinese"},
            {"id": "zf_xiaoyi",   "label": "Xiaoyi",   "desc": "female", "lang": "zh", "group": "Chinese"},
            {"id": "zm_yunjian",  "label": "Yunjian",  "desc": "male",   "lang": "zh", "group": "Chinese"},
            {"id": "zm_yunxi",    "label": "Yunxi",    "desc": "male",   "lang": "zh", "group": "Chinese"},
            {"id": "zm_yunxia",   "label": "Yunxia",   "desc": "male",   "lang": "zh", "group": "Chinese"},
            {"id": "zm_yunyang",  "label": "Yunyang",  "desc": "male",   "lang": "zh", "group": "Chinese"},
        ],
        "params": ["speed"],
        "features": [],
        "capabilities": {
            "preview": True,
            "voice_override": False,
            "instruct": False,
            "emotion": False,
            "language_select": True,
            "voice_filter": True,
            "dialogue_mode": False,
            "dialogue_editor": False,
        },
        "default_params": {
            "speed": 1.0,
        },
        "languages": [
            {"id": "en",    "label": "English (US)"},
            {"id": "en-gb", "label": "English (UK)"},
            {"id": "ja",    "label": "Japanese"},
            {"id": "zh",    "label": "Chinese"},
            {"id": "es",    "label": "Spanish"},
            {"id": "fr",    "label": "French"},
            {"id": "hi",    "label": "Hindi"},
            {"id": "it",    "label": "Italian"},
            {"id": "pt",    "label": "Portuguese"},
        ],
        "default_model": "mlx-community/Kokoro-82M-bf16",
        "default_voice": "af_heart",
    },


}

ENGINES["chatterbox"] = {
    "label": "Chatterbox V3",
    "description": "Multilingual V3 voice cloning; requires a reference recording",
    "icon": "🎭", "accent_color": "#e11d48", "accent_color_dark": "#fb7185",
    "recommended_for": ["multilingual", "cloning"],
    "models": [{"id": "mlx-community/chatterbox-multilingual-v3", "label": "Multilingual V3 · 2.7 GB", "tags": ["recommended"]}],
    "model_card": "https://huggingface.co/mlx-community/chatterbox-multilingual-v3",
    "voices": [],
    "params": ["exaggeration", "cfg_weight", "temperature", "repetition_penalty", "max_tokens"],
    "features": ["voice_cloning", "emotion"],
    "capabilities": {
        "preview": False, "voice_override": False, "instruct": False, "emotion": False,
        "language_select": True, "voice_filter": False, "dialogue_mode": False,
        "dialogue_editor": False, "ref_audio": True, "streaming": False,
    },
    "default_params": {"exaggeration": 0.1, "cfg_weight": 0.5, "temperature": 0.8,
                       "repetition_penalty": 1.2, "max_tokens": 1024},
    "languages": [{"id": code, "label": label} for code, label in [
        ("ar", "Arabic"), ("da", "Danish"), ("de", "German"), ("el", "Greek"),
        ("en", "English"), ("es", "Spanish"), ("fi", "Finnish"), ("fr", "French"),
        ("he", "Hebrew"), ("hi", "Hindi"), ("it", "Italian"), ("ja", "Japanese"),
        ("ko", "Korean"), ("ms", "Malay"), ("nl", "Dutch"), ("no", "Norwegian"),
        ("pl", "Polish"), ("pt", "Portuguese"), ("ru", "Russian"), ("sv", "Swedish"),
        ("sw", "Swahili"), ("tr", "Turkish"), ("zh", "Chinese"),
    ]],
    "default_model": "mlx-community/chatterbox-multilingual-v3", "default_voice": "",
    "default_language": "ru",
}

ENGINES["voxcpm2"] = {
    "label": "VoxCPM2",
    "description": "48 kHz multilingual speech, voice design and optional reference cloning; language is detected from text",
    "icon": "✨", "accent_color": "#0891b2", "accent_color_dark": "#22d3ee",
    "recommended_for": ["multilingual", "cloning", "voice_design"],
    "models": [
        {"id": "mlx-community/VoxCPM2-4bit", "label": "2B 4bit · 2.3 GB", "tags": ["recommended"]},
        {"id": "mlx-community/VoxCPM2-8bit", "label": "2B 8bit · 3.2 GB"},
        {"id": "mlx-community/VoxCPM2-bf16", "label": "2B bf16 · 5.0 GB"},
    ],
    "model_card": "https://huggingface.co/mlx-community/VoxCPM2-4bit",
    "voices": [], "params": ["inference_timesteps", "cfg_value", "max_tokens"],
    "features": ["voice_cloning", "voice_design"],
    "capabilities": {
        "preview": False, "voice_override": False, "instruct": True, "emotion": False,
        "language_select": False, "voice_filter": False, "dialogue_mode": False,
        "dialogue_editor": False, "ref_audio": True, "streaming": False,
    },
    "default_params": {"inference_timesteps": 10, "cfg_value": 2.0, "max_tokens": 2048},
    "languages": [{"id": code, "label": label} for code, label in [
        ("ar", "Arabic"), ("my", "Burmese"), ("zh", "Chinese"), ("da", "Danish"),
        ("nl", "Dutch"), ("en", "English"), ("fi", "Finnish"), ("fr", "French"),
        ("de", "German"), ("el", "Greek"), ("he", "Hebrew"), ("hi", "Hindi"),
        ("id", "Indonesian"), ("it", "Italian"), ("ja", "Japanese"), ("km", "Khmer"),
        ("ko", "Korean"), ("lo", "Lao"), ("ms", "Malay"), ("no", "Norwegian"),
        ("pl", "Polish"), ("pt", "Portuguese"), ("ru", "Russian"), ("es", "Spanish"),
        ("sw", "Swahili"), ("sv", "Swedish"), ("tl", "Tagalog"), ("th", "Thai"),
        ("tr", "Turkish"), ("vi", "Vietnamese"),
    ]],
    "default_model": "mlx-community/VoxCPM2-4bit", "default_voice": "",
}

# Dia2 uses a separate Swift runtime, installed by install-dia2.sh.
_dia2_binary = Path(os.environ.get("MLX_TTS_DIA2_BINARY", str(Path(__file__).resolve().parents[1] / "native/dia2/.build/release/studio-dia2")))
if _dia2_binary.is_file():
    ENGINES["dia2"] = {
        "label": "Dia2", "description": "New two-speaker English dialogue model; separate native Swift runtime",
        "icon": "🎬", "accent_color": "#7c3aed", "accent_color_dark": "#a78bfa",
        "recommended_for": ["dialogue", "two_speaker"],
        "models": [{"id": "mlx-community/Dia2-2B-bf16", "label": "2B bf16", "tags": ["recommended"]}],
        "model_card": "https://huggingface.co/mlx-community/Dia2-2B-bf16",
        "voices": [], "params": ["max_duration", "seed"], "features": ["dialogue", "voice_cloning"],
        "capabilities": {"preview": False, "voice_override": False, "instruct": False, "emotion": False,
            "language_select": False, "voice_filter": False, "dialogue_mode": True,
            "dialogue_editor": True, "ref_audio": True, "streaming": False},
        "default_params": {"max_duration": 120, "seed": 7},
        "languages": [{"id": "en", "label": "English"}],
        "default_model": "mlx-community/Dia2-2B-bf16", "default_voice": "",
    }

ENGINES.update(EXTRA_ENGINES)

PARAM_DEFS: dict = {
    "speed":              {"min": 0.5, "max": 2.0, "step": 0.1,  "default": 1.0,  "label": "Speed"},
    "temperature":        {"min": 0.0, "max": 1.5, "step": 0.05, "default": 0.7,  "label": "Temperature"},
    "top_p":              {"min": 0.0, "max": 1.0, "step": 0.05, "default": 0.9,  "label": "Top P"},
    "top_k":              {"min": 1,   "max": 200, "step": 1,    "default": 50,   "label": "Top K"},
    "repetition_penalty": {"min": 1.0, "max": 2.0, "step": 0.05, "default": 1.1,  "label": "Repetition Penalty"},
    "max_tokens":         {"min": 512, "max": 8192,"step": 256,  "default": 4096, "label": "Max Tokens"},
    "exaggeration":       {"min": 0.0, "max": 1.0, "step": 0.05, "default": 0.1, "label": "Expressiveness"},
    "cfg_weight":         {"min": 0.0, "max": 1.0, "step": 0.05, "default": 0.5, "label": "Voice guidance"},
    "inference_timesteps": {"min": 1, "max": 30, "step": 1, "default": 10, "label": "Diffusion steps"},
    "cfg_value":          {"min": 2.0, "max": 5.0, "step": 0.1, "default": 2.0, "label": "Voice guidance"},
    "max_duration":       {"min": 5, "max": 120, "step": 5, "default": 120, "label": "Maximum duration, seconds"},
    "seed":               {"min": 0, "max": 999999, "step": 1, "default": 7, "label": "Voice seed"},
}

def build_generate_kwargs(engine_id: str, model, body: dict) -> dict:
    eng = ENGINES.get(engine_id, {})
    defaults = eng.get("default_params", {})
    text = body.get("text", "")
    voice = body.get("voice") or None
    kw: dict = {"text": text, "verbose": False}

    if engine_id in EXTRA_ENGINES:
        kw.update(generate_kwargs(engine_id, body))

    elif engine_id == "qwen3":
        kw.update(
            voice=voice,
            speed=float(body.get("speed", defaults.get("speed", 1.0))),
            temperature=float(body.get("temperature", defaults.get("temperature", 0.7))),
            max_tokens=int(body.get("max_tokens", defaults.get("max_tokens", 4096))),
            lang_code={"en": "english", "ru": "russian", "zh": "chinese", "ja": "japanese",
                       "ko": "korean", "es": "spanish", "fr": "french", "de": "german",
                       "pt": "portuguese", "it": "italian"}.get(body.get("lang_code", "auto"), "auto"),
            top_p=float(body.get("top_p", defaults.get("top_p", 0.9))),
            top_k=int(body.get("top_k", defaults.get("top_k", 50))),
            repetition_penalty=float(body.get("repetition_penalty", defaults.get("repetition_penalty", 1.1))),
            stream=bool(body.get("stream", False)),
            streaming_interval=0.5,
        )
        instruct = body.get("instruct")
        if instruct:
            kw["instruct"] = instruct

    elif engine_id == "kokoro":
        kw.update(
            voice=voice or "af_heart",
            speed=float(body.get("speed", defaults.get("speed", 1.0))),
            lang_code={"en": "a", "en-gb": "b", "es": "e", "fr": "f", "hi": "h",
                       "it": "i", "ja": "j", "pt": "p", "zh": "z"}.get(body.get("lang_code", "en"), "a"),
        )

    elif engine_id == "chatterbox":
        kw.update(
            lang_code=body.get("lang_code", "ru"),
            exaggeration=float(body.get("exaggeration", defaults["exaggeration"])),
            cfg_weight=float(body.get("cfg_weight", defaults["cfg_weight"])),
            temperature=float(body.get("temperature", defaults["temperature"])),
            repetition_penalty=float(body.get("repetition_penalty", defaults["repetition_penalty"])),
            max_new_tokens=int(body.get("max_tokens", defaults["max_tokens"])),
        )

    elif engine_id == "voxcpm2":
        kw.update(
            inference_timesteps=int(body.get("inference_timesteps", defaults["inference_timesteps"])),
            cfg_value=float(body.get("cfg_value", defaults["cfg_value"])),
            max_tokens=int(body.get("max_tokens", defaults["max_tokens"])),
        )
        if body.get("instruct"):
            kw["instruct"] = body["instruct"]

    return kw


def needs_ref_audio(engine_id: str, model_id: str) -> bool:
    if engine_id == "qwen3" and "Base" in model_id:
        return True
    return False
