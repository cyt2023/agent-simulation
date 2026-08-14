from types import SimpleNamespace

import pytest

from media_service.app.providers.openai import OpenAIAsrProvider, OpenAITtsProvider


class FakeTranscriptions:
    def __init__(self, response):
        self.response = response
        self.calls = []

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        return self.response


class FakeClient:
    def __init__(self, response):
        self.transcriptions = FakeTranscriptions(response)
        self.audio = SimpleNamespace(transcriptions=self.transcriptions)


async def audio_chunks():
    yield b"\x00\x00" * 480


@pytest.mark.asyncio
async def test_gpt4o_transcription_uses_json_response_format():
    client = FakeClient(SimpleNamespace(text="A usable transcript."))
    provider = OpenAIAsrProvider("gpt-4o-transcribe", "test-key", client=client)

    results = [item async for item in provider.transcribe(audio_chunks(), speaker="t1")]

    assert client.transcriptions.calls[0]["response_format"] == "json"
    assert [item.text for item in results] == ["A usable transcript."]


@pytest.mark.asyncio
async def test_whisper_transcription_keeps_segment_timestamps():
    response = SimpleNamespace(
        text="Segmented transcript.",
        segments=[SimpleNamespace(text="Segmented transcript.", start=0.25, end=1.5)],
    )
    client = FakeClient(response)
    provider = OpenAIAsrProvider("whisper-1", "test-key", client=client)

    results = [item async for item in provider.transcribe(audio_chunks(), speaker="t2")]

    assert client.transcriptions.calls[0]["response_format"] == "verbose_json"
    assert client.transcriptions.calls[0]["language"] == "zh"
    assert results[0].start_ms == 250
    assert results[0].end_ms == 1500


class FakeStreamingSpeechResponse:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return None

    async def iter_bytes(self):
        yield b"natural-pcm"


class FakeStreamingSpeech:
    def __init__(self):
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return FakeStreamingSpeechResponse()


@pytest.mark.asyncio
async def test_modern_tts_receives_conversational_delivery_instructions():
    speech = FakeStreamingSpeech()
    client = SimpleNamespace(
        audio=SimpleNamespace(
            speech=SimpleNamespace(with_streaming_response=speech)
        )
    )
    provider = OpenAITtsProvider(
        "gpt-4o-mini-tts",
        "marin",
        "test-key",
        instructions="Speak naturally.",
        client=client,
    )

    chunks = [chunk async for chunk in provider.synthesize("Hello")]

    assert chunks == [b"natural-pcm"]
    assert speech.calls[0]["instructions"] == "Speak naturally."


@pytest.mark.asyncio
async def test_legacy_tts_omits_unsupported_instructions():
    speech = FakeStreamingSpeech()
    client = SimpleNamespace(
        audio=SimpleNamespace(
            speech=SimpleNamespace(with_streaming_response=speech)
        )
    )
    provider = OpenAITtsProvider(
        "tts-1", "alloy", "test-key", instructions="Ignored.", client=client
    )

    _ = [chunk async for chunk in provider.synthesize("Hello")]

    assert "instructions" not in speech.calls[0]
