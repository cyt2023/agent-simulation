from __future__ import annotations

import asyncio
from array import array
import base64
from dataclasses import dataclass
import json
import time
from typing import Awaitable, Callable

import websockets


AudioCallback = Callable[[bytes], Awaitable[None]]


@dataclass(frozen=True)
class RealtimeSpeechResult:
    user_text: str
    assistant_text: str
    provider_version: str
    latency_ms: int


class OpenAIRealtimeSpeechProvider:
    """One native speech-to-speech Realtime response for each detected turn.

    Study 1 owns the meeting VAD because it records separate LiveKit tracks and
    speaker identities.  Each committed utterance is sent to Realtime as PCM;
    model audio is streamed straight back into the proxy's LiveKit track.
    """

    def __init__(
        self,
        model: str,
        api_key: str,
        *,
        voice: str = "marin",
        transcription_model: str = "gpt-4o-transcribe",
        language: str = "zh",
    ):
        self.model = model
        self.api_key = api_key
        self.voice = voice
        self.transcription_model = transcription_model
        self.language = language
        self.version = f"openai-realtime:{model}:{voice}"

    async def respond(
        self,
        pcm_s16le_48khz: bytes,
        *,
        instructions: str,
        on_audio: AudioCallback,
    ) -> RealtimeSpeechResult:
        pcm_24khz = _downsample_48k_to_24k(pcm_s16le_48khz)
        return await self._run(
            instructions=instructions,
            on_audio=on_audio,
            pcm_24khz=pcm_24khz,
        )

    async def speak_text(
        self,
        text: str,
        *,
        instructions: str,
        on_audio: AudioCallback,
    ) -> RealtimeSpeechResult:
        return await self._run(
            instructions=instructions,
            on_audio=on_audio,
            text=text,
        )

    async def _run(
        self,
        *,
        instructions: str,
        on_audio: AudioCallback,
        pcm_24khz: bytes | None = None,
        text: str | None = None,
    ) -> RealtimeSpeechResult:
        started = time.monotonic()
        url = f"wss://api.openai.com/v1/realtime?model={self.model}"
        headers = {"Authorization": f"Bearer {self.api_key}"}
        user_text = ""
        assistant_text = ""
        response_done = False
        async with websockets.connect(
            url,
            additional_headers=headers,
            open_timeout=20,
            close_timeout=5,
            max_size=8 * 1024 * 1024,
        ) as socket:
            await socket.send(
                json.dumps(
                    {
                        "type": "session.update",
                        "session": {
                            "type": "realtime",
                            "model": self.model,
                            "instructions": instructions,
                            "audio": {
                                "input": {
                                    "format": {"type": "audio/pcm", "rate": 24000},
                                    "transcription": {
                                        "model": self.transcription_model,
                                        "language": self.language,
                                        "prompt": (
                                            "以下是简体中文团队讨论。请完整识别整句话，不要翻译成英文；"
                                            "可能涉及 AI Proxy、Principal、T1、T2、实验和旅行方案。"
                                            if self.language.startswith("zh")
                                            else "Natural team discussion with an AI Proxy."
                                        ),
                                    },
                                    "turn_detection": None,
                                },
                                "output": {
                                    "format": {"type": "audio/pcm", "rate": 24000},
                                    "voice": self.voice,
                                },
                            },
                        },
                    },
                    ensure_ascii=False,
                )
            )
            if pcm_24khz is not None:
                for offset in range(0, len(pcm_24khz), 24_000):
                    await socket.send(
                        json.dumps(
                            {
                                "type": "input_audio_buffer.append",
                                "audio": base64.b64encode(
                                    pcm_24khz[offset : offset + 24_000]
                                ).decode("ascii"),
                            }
                        )
                    )
                await socket.send(json.dumps({"type": "input_audio_buffer.commit"}))
            else:
                await socket.send(
                    json.dumps(
                        {
                            "type": "conversation.item.create",
                            "item": {
                                "type": "message",
                                "role": "user",
                                "content": [{"type": "input_text", "text": text or ""}],
                            },
                        },
                        ensure_ascii=False,
                    )
                )
            await socket.send(json.dumps({"type": "response.create"}))

            while not response_done:
                raw = await asyncio.wait_for(socket.recv(), timeout=45)
                event = json.loads(raw)
                event_type = str(event.get("type") or "")
                if event_type == "error":
                    detail = event.get("error") or {}
                    raise RuntimeError(detail.get("message") or "OpenAI Realtime error")
                if (
                    "input_audio_transcription" in event_type
                    and event_type.endswith(".completed")
                ):
                    user_text = _event_transcript(event) or user_text
                if event_type in {"response.output_audio.delta", "response.audio.delta"}:
                    audio = event.get("delta") or ""
                    if audio:
                        await on_audio(base64.b64decode(audio))
                if (
                    event_type.startswith("response.")
                    and "audio_transcript" in event_type
                    and event_type.endswith(".delta")
                ):
                    assistant_text += str(event.get("delta") or "")
                if (
                    event_type.startswith("response.")
                    and "audio_transcript" in event_type
                    and event_type.endswith(".done")
                ):
                    assistant_text = _event_transcript(event) or assistant_text
                if event_type == "response.done":
                    assistant_text = _response_transcript(event) or assistant_text
                    response_done = True
        return RealtimeSpeechResult(
            user_text=user_text.strip(),
            assistant_text=assistant_text.strip(),
            provider_version=self.version,
            latency_ms=round((time.monotonic() - started) * 1000),
        )


def _event_transcript(event: dict) -> str:
    item = event.get("item") or {}
    content = item.get("content") or []
    first = content[0] if content else {}
    return str(
        event.get("transcript")
        or item.get("transcript")
        or first.get("transcript")
        or ""
    )


def _response_transcript(event: dict) -> str:
    response = event.get("response") or {}
    parts: list[str] = []
    for item in response.get("output") or []:
        for content in item.get("content") or []:
            value = content.get("transcript") or content.get("text")
            if value:
                parts.append(str(value))
    return " ".join(parts).strip()


def _downsample_48k_to_24k(pcm_s16le: bytes) -> bytes:
    """Portable mono s16le 2:1 downsample with a two-sample box filter."""
    samples = array("h")
    samples.frombytes(pcm_s16le[: len(pcm_s16le) - (len(pcm_s16le) % 2)])
    output = array("h")
    for index in range(0, len(samples) - 1, 2):
        output.append(round((int(samples[index]) + int(samples[index + 1])) / 2))
    return output.tobytes()
