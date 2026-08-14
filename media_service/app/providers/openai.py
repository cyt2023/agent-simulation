from __future__ import annotations

from collections.abc import AsyncIterator
import io
import wave

from openai import AsyncOpenAI

from .base import AsrResult


def _openai_client(api_key: str, base_url: str | None = None):
    arguments = {"api_key": api_key}
    if base_url:
        arguments["base_url"] = base_url
    return AsyncOpenAI(**arguments)


def _wav_file(pcm_s16le: bytes, sample_rate: int = 48000) -> io.BytesIO:
    output = io.BytesIO()
    with wave.open(output, "wb") as value:
        value.setnchannels(1)
        value.setsampwidth(2)
        value.setframerate(sample_rate)
        value.writeframes(pcm_s16le)
    output.seek(0)
    output.name = "utterance.wav"
    return output


class OpenAIAsrProvider:
    def __init__(
        self,
        model: str,
        api_key: str,
        *,
        language: str = "zh",
        base_url: str | None = None,
        client=None,
    ):
        self.model = model
        self.language = language
        self.version = f"openai:{model}"
        self.client = client or _openai_client(api_key, base_url)

    async def transcribe(self, audio: AsyncIterator[bytes], *, speaker: str):
        pcm = b""
        async for chunk in audio:
            pcm += chunk
        # Segment timestamps require verbose_json, but the GPT-4o
        # transcription family accepts only json/text. Keep the richer
        # response for Whisper while using the compatible response shape for
        # current OpenAI transcription models.
        response_format = (
            "verbose_json" if self.model.casefold().startswith("whisper-") else "json"
        )
        response = await self.client.audio.transcriptions.create(
            model=self.model,
            file=_wav_file(pcm),
            language=self.language,
            response_format=response_format,
        )
        segments = getattr(response, "segments", None) or []
        if segments:
            for segment in segments:
                start = getattr(segment, "start", 0)
                end = getattr(segment, "end", start)
                yield AsrResult(
                    text=getattr(segment, "text", "").strip(),
                    start_ms=round(start * 1000),
                    end_ms=max(round(end * 1000), round(start * 1000) + 1),
                    confidence=None,
                    is_final=True,
                )
            return
        text = getattr(response, "text", "").strip()
        if text:
            duration_ms = max(1, len(pcm) // 96)
            yield AsrResult(text, 0, duration_ms, None, True)


class OpenAILanguageModelProvider:
    def __init__(self, model: str, api_key: str, *, base_url: str | None = None):
        self.model = model
        self.version = f"openai:{model}"
        self.client = _openai_client(api_key, base_url)

    async def complete(self, *, system_prompt: str, input_text: str) -> str:
        response = await self.client.chat.completions.create(
            model=self.model,
            temperature=0,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": input_text},
            ],
        )
        return response.choices[0].message.content or ""


class OpenAITtsProvider:
    def __init__(
        self,
        model: str,
        voice: str,
        api_key: str,
        *,
        instructions: str | None = None,
        base_url: str | None = None,
        client=None,
    ):
        self.model = model
        self.voice = voice
        self.instructions = instructions
        self.version = f"openai:{model}:{voice}"
        self.client = client or _openai_client(api_key, base_url)

    async def synthesize(self, text: str) -> AsyncIterator[bytes]:
        request = {
            "model": self.model,
            "voice": self.voice,
            "input": text,
            "response_format": "pcm",
        }
        # The newer speech models support delivery-direction instructions;
        # legacy tts-1 variants reject this parameter.
        if self.instructions and not self.model.startswith("tts-1"):
            request["instructions"] = self.instructions
        async with self.client.audio.speech.with_streaming_response.create(
            **request
        ) as response:
            async for chunk in response.iter_bytes():
                yield chunk
