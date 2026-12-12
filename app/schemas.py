"""Validate browser/API inputs before loading models or scheduling work."""

from typing import Literal
import re

from pydantic import BaseModel, ConfigDict, Field, model_validator

from engines import ENGINES


class GenerationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    engine: str = "qwen3"
    model: str | None = None
    text: str = Field(min_length=1, max_length=20000)
    voice: str = Field(default="", max_length=100)
    lang_code: str | None = None
    instruct: str | None = Field(default=None, max_length=2000)
    ref_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}\.[a-zA-Z0-9]+$")
    ref_id_2: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}\.[a-zA-Z0-9]+$")
    ref_text: str | None = Field(default=None, max_length=5000)
    speed: float | None = Field(default=None, ge=0.5, le=2)
    temperature: float | None = Field(default=None, ge=0, le=1.5)
    top_p: float | None = Field(default=None, ge=0, le=1)
    top_k: int | None = Field(default=None, ge=1, le=200)
    repetition_penalty: float | None = Field(default=None, ge=1, le=2)
    max_tokens: int | None = Field(default=None, ge=128, le=8192)
    exaggeration: float | None = Field(default=None, ge=0, le=1)
    cfg_weight: float | None = Field(default=None, ge=0, le=1)
    inference_timesteps: int | None = Field(default=None, ge=1, le=30)
    cfg_value: float | None = Field(default=None, ge=2, le=5)
    max_duration: int | None = Field(default=None, ge=5, le=120)
    seed: int | None = Field(default=None, ge=0, le=999999)
    stream: bool = False
    job_id: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9-]{16,64}$")
    type: str | None = Field(default=None, max_length=40)
    emotion: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def validate_engine(self):
        engine = ENGINES.get(self.engine)
        if not engine:
            if self.engine == "dia2":
                raise ValueError(
                    "Dia2 runtime is not installed; run bash install-dia2.sh"
                )
            raise ValueError("Unknown speech engine")
        self.text = self.text.strip()
        if not self.text:
            raise ValueError("Text is required")
        self.model = self.model or engine["default_model"]
        if self.model not in {m["id"] for m in engine["models"]}:
            raise ValueError("Model does not belong to the selected engine")
        languages = {item["id"] for item in engine["languages"]}
        if self.lang_code and self.lang_code not in languages:
            raise ValueError("Unsupported language for this engine")
        if self.engine == "qwen3":
            if "CustomVoice" in self.model:
                self.voice = self.voice or engine["default_voice"]
            if "Base" in self.model and not self.ref_id:
                raise ValueError("Voice cloning requires reference audio")
            if "VoiceDesign" in self.model and not (self.instruct or "").strip():
                raise ValueError("Voice design requires a voice description")
        if self.ref_id_2 and (self.engine != "moss" or not self.ref_id):
            raise ValueError(
                "A second reference requires MOSS-TTSD and an S1 reference"
            )
        if engine.get("runtime"):
            if self.ref_id and not engine["capabilities"]["ref_audio"]:
                raise ValueError("This engine does not accept reference audio")
            if self.voice and self.voice not in {v["id"] for v in engine["voices"]}:
                raise ValueError("Unknown voice for this engine")
            self.voice = self.voice or engine["default_voice"]
        if self.engine == "chatterbox" and not self.ref_id:
            raise ValueError("Chatterbox V3 requires reference audio")
        if self.engine == "dia2" and self.ref_id and not (self.ref_text or "").strip():
            raise ValueError(
                "Dia2 reference conditioning requires the reference transcript"
            )
        if self.engine == "dia2" and set(re.findall(r"\[S(\d+)\]", self.text)) - {
            "1",
            "2",
        }:
            raise ValueError("Dia2 supports only [S1] and [S2]")
        if not engine["capabilities"].get("language_select", True):
            self.lang_code = None
        elif self.lang_code is None and engine.get("default_language"):
            self.lang_code = engine["default_language"]
        if engine["capabilities"].get("streaming") is False:
            self.stream = False
        if (
            self.engine == "kokoro"
            and self.voice
            and self.voice not in {v["id"] for v in engine["voices"]}
        ):
            raise ValueError("Unknown Kokoro voice")
        return self


class PreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    engine: Literal["qwen3", "kokoro"] = "qwen3"
    model: str | None = None
    voice: str = Field(default="", max_length=100)
    lang_code: str | None = None

    @model_validator(mode="after")
    def validate_preview(self):
        engine = ENGINES[self.engine]
        self.model = self.model or engine["default_model"]
        if self.model not in {m["id"] for m in engine["models"]}:
            raise ValueError("Model does not belong to the selected engine")
        if self.engine == "qwen3" and "CustomVoice" not in self.model:
            raise ValueError("Voice preview requires a CustomVoice model")
        if (
            self.engine == "kokoro"
            and self.voice
            and self.voice not in {v["id"] for v in engine["voices"]}
        ):
            raise ValueError("Unknown Kokoro voice")
        if self.lang_code and self.lang_code not in {
            v["id"] for v in engine["languages"]
        }:
            raise ValueError("Unsupported language")
        return self


class CancelRequest(BaseModel):
    job_id: str = Field(pattern=r"^[a-zA-Z0-9-]{16,64}$")
