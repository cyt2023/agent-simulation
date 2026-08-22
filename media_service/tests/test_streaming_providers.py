from __future__ import annotations

import pytest

from media_service.app.config import Settings


def test_formal_vad_defaults_match_accepted_realtime_harness():
    settings = Settings(
        media_database_url="sqlite+pysqlite:///:memory:",
        a_to_b_service_token="a-secret",
        study1_internal_api_key="b-secret",
        livekit_api_key="devkey",
        livekit_api_secret="test-livekit-secret-at-least-32-bytes",
    )

    assert settings.formal_vad_threshold == 350
    assert settings.formal_vad_min_speech_ms == 250
    assert settings.formal_vad_end_silence_ms == 600


@pytest.mark.parametrize(
    ("provider", "realtime_enabled", "api_key", "message"),
    (
        ("mock", True, None, "MEDIA_PROVIDER=openai"),
        ("openai", False, "test-key", "OPENAI_REALTIME_ENABLED=true"),
        ("openai", True, None, "OPENAI_API_KEY"),
    ),
)
def test_frozen_formal_release_requires_openai_realtime(
    provider, realtime_enabled, api_key, message
):
    with pytest.raises(ValueError, match=message):
        Settings(
            media_database_url="sqlite+pysqlite:///:memory:",
            a_to_b_service_token="a-secret",
            study1_internal_api_key="b-secret",
            livekit_api_key="devkey",
            livekit_api_secret="test-livekit-secret-at-least-32-bytes",
            media_provider=provider,
            openai_api_key=api_key,
            openai_realtime_enabled=realtime_enabled,
            study1_release_id="study1-release-v2",
            study1_release_checksum="checksum-v2",
        )


@pytest.mark.asyncio
async def test_asr_stream_emits_partial_before_final():
    from media_service.app.audio_format import PcmFrame
    from media_service.app.providers.mock import MockAsrProvider

    session = await MockAsrProvider().open_asr_session(utterance_id="u1")
    await session.push(PcmFrame(b"frame", 16000, 1, 1))
    await session.commit()
    events = [event async for event in session.events()]

    assert [event.kind for event in events] == ["partial", "final"]
    assert events[-1].utterance_id == "u1"


def test_formal_mode_rejects_legacy_proxy_chain():
    from media_service.app.providers.factory import (
        ProviderCapabilityError,
        create_provider_bundle,
    )

    settings = Settings(
        media_database_url="sqlite+pysqlite:///:memory:",
        a_to_b_service_token="a-secret",
        study1_internal_api_key="b-secret",
        livekit_api_key="devkey",
        livekit_api_secret="test-livekit-secret-at-least-32-bytes",
        media_provider="openai",
        openai_api_key="test-key",
        openai_asr_model="whisper-1",
        openai_realtime_enabled=False,
    )

    with pytest.raises(ProviderCapabilityError):
        create_provider_bundle(settings, formal=True)


def test_formal_mode_uses_realtime_and_keeps_batch_asr_only_for_recovery():
    from media_service.app.providers.factory import create_provider_bundle

    settings = Settings(
        media_database_url="sqlite+pysqlite:///:memory:",
        a_to_b_service_token="a-secret",
        study1_internal_api_key="b-secret",
        livekit_api_key="devkey",
        livekit_api_secret="test-livekit-secret-at-least-32-bytes",
        media_provider="openai",
        openai_api_key="test-key",
        openai_asr_model="whisper-1",
        openai_realtime_enabled=True,
    )

    bundle = create_provider_bundle(settings, formal=True)

    assert bundle.realtime_speech is not None
    assert bundle.realtime_speech.version.startswith("openai-realtime:")
    assert bundle.asr.version == "openai:gpt-4o-transcribe"


def test_mock_bundle_declares_streaming_capabilities():
    from media_service.app.providers.factory import create_provider_bundle

    settings = Settings(
        media_database_url="sqlite+pysqlite:///:memory:",
        a_to_b_service_token="a-secret",
        study1_internal_api_key="b-secret",
        livekit_api_key="devkey",
        livekit_api_secret="test-livekit-secret-at-least-32-bytes",
        media_provider="mock",
    )

    bundle = create_provider_bundle(settings, formal=True)

    assert bundle.capabilities.streaming_asr is True
    assert bundle.capabilities.streaming_tts is True


def test_openai_bundle_passes_compatible_base_url(monkeypatch):
    from media_service.app.providers import openai as openai_module
    from media_service.app.providers.factory import create_provider_bundle

    created_clients = []

    class FakeAsyncOpenAI:
        def __init__(self, *, api_key, base_url=None):
            created_clients.append({"api_key": api_key, "base_url": base_url})

    monkeypatch.setattr(openai_module, "AsyncOpenAI", FakeAsyncOpenAI)
    settings = Settings(
        media_database_url="sqlite+pysqlite:///:memory:",
        a_to_b_service_token="a-secret",
        study1_internal_api_key="b-secret",
        livekit_api_key="devkey",
        livekit_api_secret="test-livekit-secret-at-least-32-bytes",
        media_provider="openai",
        openai_api_key="compatible-key",
        openai_base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
    )

    create_provider_bundle(settings, formal=False)

    assert created_clients == [
        {
            "api_key": "compatible-key",
            "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        },
        {
            "api_key": "compatible-key",
            "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        },
        {
            "api_key": "compatible-key",
            "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        },
    ]
