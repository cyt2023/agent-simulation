from __future__ import annotations

from dataclasses import dataclass

from ..config import Settings
from .azure import AzureAsrProvider, AzureLanguageModelProvider, AzureTtsProvider
from .base import (
    LanguageModelProvider,
    ProviderCapabilities,
    StreamingAsrProvider,
    StreamingTtsProvider,
)
from .mock import MockAsrProvider, MockLanguageModelProvider, MockTtsProvider
from .openai import OpenAIAsrProvider, OpenAILanguageModelProvider, OpenAITtsProvider
from .openai_speech_realtime import OpenAIRealtimeSpeechProvider


class ProviderCapabilityError(ValueError):
    pass


@dataclass(frozen=True)
class ProviderBundle:
    asr: StreamingAsrProvider
    llm: LanguageModelProvider
    tts: StreamingTtsProvider
    capabilities: ProviderCapabilities
    realtime_speech: OpenAIRealtimeSpeechProvider | None = None


def create_providers(settings: Settings) -> ProviderBundle:
    return create_provider_bundle(settings, formal=False)


def create_provider_bundle(settings: Settings, *, formal: bool = False) -> ProviderBundle:
    provider = settings.media_provider.strip().lower()
    if provider == "mock":
        return ProviderBundle(
            MockAsrProvider(),
            MockLanguageModelProvider(),
            MockTtsProvider(),
            ProviderCapabilities(
                streaming_asr=True,
                streaming_llm=True,
                streaming_tts=True,
                batch_asr=False,
            ),
            None,
        )
    if provider == "openai":
        if not settings.openai_api_key:
            raise ValueError("OPENAI_API_KEY is required for MEDIA_PROVIDER=openai")
        if formal and not settings.openai_realtime_enabled:
            raise ProviderCapabilityError(
                "Formal Study 1 requires OPENAI_REALTIME_ENABLED=true; "
                "the legacy ASR -> LLM -> TTS Proxy chain is disabled"
            )
        openai_base_url = settings.openai_base_url
        # Formal Proxy turns use the native Realtime speech provider below. This
        # batch provider is retained only for finalize-time transcript recovery;
        # it is never allowed to generate a late Proxy answer.
        asr_model = (
            settings.openai_realtime_transcription_model
            if formal
            else settings.openai_asr_model
        )
        asr = OpenAIAsrProvider(
            asr_model,
            settings.openai_api_key,
            language=settings.openai_asr_language,
            base_url=openai_base_url,
        )
        return ProviderBundle(
            asr,
            OpenAILanguageModelProvider(
                settings.openai_llm_model,
                settings.openai_api_key,
                base_url=openai_base_url,
            ),
            OpenAITtsProvider(
                settings.openai_tts_model,
                settings.openai_tts_voice,
                settings.openai_api_key,
                instructions=settings.openai_tts_instructions,
                base_url=openai_base_url,
            ),
            ProviderCapabilities(
                streaming_asr=formal and settings.openai_realtime_enabled,
                streaming_llm=False,
                streaming_tts=True,
                batch_asr=True,
            ),
            (
                OpenAIRealtimeSpeechProvider(
                    settings.openai_realtime_model,
                    settings.openai_api_key,
                    voice=settings.openai_realtime_voice,
                    transcription_model=settings.openai_realtime_transcription_model,
                    language=settings.openai_asr_language,
                )
                if settings.openai_realtime_enabled
                else None
            ),
        )
    if provider == "azure":
        if formal:
            raise ProviderCapabilityError(
                "Formal Study 1 requires a streaming ASR adapter; Azure batch ASR is disabled"
            )
        if not settings.azure_openai_endpoint or not settings.azure_openai_api_key:
            raise ValueError(
                "AZURE_OPENAI_ENDPOINT and AZURE_OPENAI_API_KEY are required"
            )
        arguments = (
            settings.azure_openai_endpoint,
            settings.azure_openai_api_key,
            settings.azure_openai_api_version,
        )
        return ProviderBundle(
            AzureAsrProvider(settings.azure_whisper_deployment, *arguments),
            AzureLanguageModelProvider(settings.azure_openai_deployment, *arguments),
            AzureTtsProvider(
                settings.azure_tts_deployment,
                settings.openai_tts_voice,
                *arguments,
            ),
            ProviderCapabilities(
                streaming_asr=False,
                streaming_llm=False,
                streaming_tts=True,
                batch_asr=True,
            ),
            None,
        )
    raise ValueError(f"Unsupported MEDIA_PROVIDER: {settings.media_provider}")
