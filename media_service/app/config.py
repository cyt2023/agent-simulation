from __future__ import annotations

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "media_service/.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    media_database_url: str
    media_database_schema: str = "study1_media"
    a_to_b_service_token: str = Field(min_length=1)
    study1_internal_api_key: str = Field(min_length=1)
    a_base_url: str = "http://backend:5000"
    livekit_url: str = "ws://livekit:7880"
    livekit_public_url: str | None = None
    livekit_api_key: str = Field(min_length=1)
    livekit_api_secret: str = Field(min_length=1)
    livekit_token_ttl_seconds: int = Field(default=300, ge=60, le=900)
    media_root: str = "/app/media"
    captions_enabled: bool = False
    media_provider: str = "mock"
    openai_api_key: str | None = None
    openai_base_url: str | None = None
    openai_llm_model: str = "gpt-4o-mini"
    openai_asr_model: str = "whisper-1"
    openai_asr_language: str = "zh"
    openai_tts_model: str = "tts-1"
    openai_tts_voice: str = "alloy"
    openai_realtime_enabled: bool = True
    openai_realtime_model: str = "gpt-realtime-2.1"
    openai_realtime_voice: str = "marin"
    openai_realtime_transcription_model: str = "gpt-4o-transcribe"
    formal_vad_threshold: int = Field(default=350, ge=50, le=5000)
    # Keep formal meetings aligned with the locally accepted Realtime harness:
    # short natural replies are retained and turn completion feels immediate.
    formal_vad_min_speech_ms: int = Field(default=250, ge=100, le=3000)
    formal_vad_end_silence_ms: int = Field(default=600, ge=300, le=5000)
    formal_barge_in_min_speech_ms: int = Field(default=450, ge=180, le=3000)
    openai_tts_instructions: str = (
        "Speak like a calm, natural participant in a small team meeting. "
        "Use a warm conversational tone, varied but subtle intonation, short pauses, "
        "and a moderate pace. Match the language of the text exactly. For Chinese, "
        "speak natural standard Mandarin with conversational phrasing. Do not sound "
        "like an announcer or read a script."
    )
    azure_openai_endpoint: str | None = None
    azure_openai_api_key: str | None = None
    azure_openai_deployment: str = "gpt-4o"
    azure_openai_api_version: str = "2024-12-01-preview"
    azure_whisper_deployment: str = "whisper"
    azure_tts_deployment: str = "tts"
    proxy_prompt_version: str = "proxy-v1"
    summary_prompt_version: str = "neutral-summary-v1"
    study1_release_id: str | None = None
    study1_release_checksum: str | None = None
    callback_timeout_seconds: float = Field(default=10.0, gt=0, le=60)
    callback_poll_seconds: float = Field(default=2.0, ge=0.25, le=30)

    @model_validator(mode="after")
    def reject_production_placeholders(self):
        frozen_release = bool(
            str(self.study1_release_id or "").strip()
            or str(self.study1_release_checksum or "").strip()
        )
        if frozen_release and self.media_provider.strip().lower() != "openai":
            raise ValueError(
                "A frozen formal Study 1 release requires MEDIA_PROVIDER=openai"
            )
        if frozen_release and not self.openai_realtime_enabled:
            raise ValueError(
                "A frozen formal Study 1 release requires OPENAI_REALTIME_ENABLED=true"
            )
        if frozen_release and not str(self.openai_api_key or "").strip():
            raise ValueError(
                "A frozen formal Study 1 release requires OPENAI_API_KEY"
            )
        if self.media_database_url.startswith("sqlite"):
            return self
        sensitive = {
            "A_TO_B_SERVICE_TOKEN": self.a_to_b_service_token,
            "STUDY1_INTERNAL_API_KEY": self.study1_internal_api_key,
            "LIVEKIT_API_SECRET": self.livekit_api_secret,
        }
        for name, value in sensitive.items():
            lowered = value.casefold()
            if (
                len(value) < 32
                or "change-me" in lowered
                or lowered in {"secret", "password", "devsecret"}
            ):
                raise ValueError(
                    f"{name} must be a non-placeholder secret of at least 32 characters"
                )
        if self.livekit_api_key.casefold() in {"devkey", "change-me"}:
            raise ValueError("LIVEKIT_API_KEY must not use a placeholder value")
        return self
